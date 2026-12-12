from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.db import get_db
from app.deps import AuthContext, require_admin, require_any
from app.models.vat import VatRate
from app.schemas.vat import (
    CalcIn, CalcOut, LineCalcOut, RateTotalOut, SuggestIn, SuggestOut, VatRateCreate, VatRateOut, VatRateUpdate,
)
from app.services import audit
from app.services.company import get_company
from app.services.vat_engine import LineInput, calc_invoice, suggest_vat_code
from app.services.vat_rates import check_no_overlap, rate_on, rates_on, to_info

router = APIRouter(tags=["vat"])


@router.get("/vat-rates", response_model=list[VatRateOut])
def list_rates(on: date | None = Query(None, description="Only rates valid on this date"),
               _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    if on:
        return rates_on(db, on)
    return db.scalars(select(VatRate).order_by(VatRate.code, VatRate.valid_from)).all()


@router.post("/vat-rates", response_model=VatRateOut, status_code=201)
def create_rate(data: VatRateCreate, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    if data.valid_to and data.valid_to < data.valid_from:
        raise AppError(422, "bad_period", "De einddatum ligt voor de begindatum.")
    existing_kind = db.scalar(select(VatRate.kind).where(VatRate.code == data.code).limit(1))
    if existing_kind and existing_kind != data.kind:
        raise AppError(422, "kind_mismatch", "Een bestaande btw-code kan niet van soort veranderen.")
    check_no_overlap(db, data.code, data.valid_from, data.valid_to)
    rate = VatRate(**data.model_dump(), is_active=True)
    db.add(rate)
    db.flush()
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="vat_rate", entity_id=rate.id,
                 new=audit.snapshot(rate), ip=ctx.ip)
    db.commit()
    return rate


@router.patch("/vat-rates/{rate_id}", response_model=VatRateOut)
def update_rate(rate_id: int, data: VatRateUpdate, ctx: AuthContext = Depends(require_admin),
                db: Session = Depends(get_db)):
    """Percentage, code and start date can't be changed: a law change is a new row."""
    rate = db.get(VatRate, rate_id)
    if not rate:
        raise not_found("Btw-tarief")
    changes = data.model_dump(exclude_unset=True)
    if "valid_to" in changes:
        if changes["valid_to"] and changes["valid_to"] < rate.valid_from:
            raise AppError(422, "bad_period", "De einddatum ligt voor de begindatum.")
        check_no_overlap(db, rate.code, rate.valid_from, changes["valid_to"], exclude_id=rate.id)
    before = audit.snapshot(rate)
    for k, v in changes.items():
        setattr(rate, k, v)
    db.flush()
    old, new = audit.diff(before, audit.snapshot(rate))
    if new:
        audit.record(db, user_id=ctx.user.id, action="update", entity_type="vat_rate", entity_id=rate.id,
                     old=old, new=new, ip=ctx.ip)
    db.commit()
    return rate


@router.post("/vat/calculate", response_model=CalcOut)
def calculate(data: CalcIn, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    """Preview of invoice totals with the same engine that books the invoice."""
    kor = get_company(db).kor_enabled
    cache: dict[str, object] = {}

    def info(code: str):
        if code not in cache:
            cache[code] = to_info(rate_on(db, code, data.date))
        return cache[code]

    totals = calc_invoice([LineInput(quantity=l.quantity, unit_price=l.unit_price, rate=info(l.vat_code),  # type: ignore[arg-type]
                                     discount_percentage=l.discount_percentage) for l in data.lines], kor=kor)
    return CalcOut(
        lines=[LineCalcOut(net=r.net, vat=r.vat, gross=r.gross) for r in totals.lines],
        per_rate=[RateTotalOut(code=t.rate.code, percentage=t.rate.percentage, net=t.net, vat=t.vat) for t in totals.per_rate],
        net=totals.net, vat=totals.vat, gross=totals.gross, invoice_texts=totals.invoice_texts, kor=kor,
    )


@router.post("/vat/suggest", response_model=SuggestOut)
def suggest(data: SuggestIn, _: AuthContext = Depends(require_any)):
    return SuggestOut(vat_code=suggest_vat_code(data.customer_type, data.item_vat_code,
                                                customer_country=data.country.upper(),
                                                has_valid_vat_id=data.has_valid_vat_id))
