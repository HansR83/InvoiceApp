from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.core.money import money_json
from app.db import get_db
from app.deps import FINANCE_WRITE, AuthContext, require_admin, require_any, require_roles
from app.models.periods import BookYear, VatFrequency, VatPeriod
from app.models.user import User
from app.schemas.common import Str
from app.services import periods as svc
from app.services import reports

router = APIRouter(tags=["periods"])
require_finance = require_roles(*FINANCE_WRITE)


class YearIn(BaseModel):
    start_date: date
    end_date: date
    name: Str | None = Field(default=None, max_length=40)
    vat_frequency: VatFrequency = VatFrequency.QUARTER


class ReasonIn(BaseModel):
    reason: Str = Field(min_length=5, max_length=300)


class FrequencyIn(BaseModel):
    start_date: date
    frequency: VatFrequency


def _user_email(db: Session, uid: int | None) -> str | None:
    return db.scalar(select(User.email).where(User.id == uid)) if uid else None


def _period_out(db: Session, p: VatPeriod) -> dict:
    return {"id": p.id, "label": p.label, "start_date": p.start_date, "end_date": p.end_date, "frequency": p.frequency.value,
            "status": p.status.value, "filed_at": p.filed_at, "filed_by": _user_email(db, p.filed_by),
            "settlement_entry_id": p.settlement_entry_id, "ended": p.end_date < date.today()}


def _year_out(db: Session, y: BookYear, detail: bool = False) -> dict:
    out = {"id": y.id, "name": y.name, "start_date": y.start_date, "end_date": y.end_date, "status": y.status.value,
           "closed_at": y.closed_at, "closed_by": _user_email(db, y.closed_by), "closing_entry_id": y.closing_entry_id,
           "result": svc.result_of_year(db, y), "contains_today": y.contains(date.today())}
    if detail:
        prev = svc.previous_year(db, y)
        out["previous"] = {"id": prev.id, "name": prev.name, "status": prev.status.value} if prev else None
        out["checklist"] = svc.close_checklist(db, y) if y.status.value == "open" else []
        out["vat_periods"] = [_period_out(db, p) for p in svc.vat_periods_between(db, y.start_date, y.end_date)]
        opening = reports.balance_sheet(db, y.start_date - timedelta(days=1)) if prev else None
        out["opening_balance"] = opening
    return out


def _load_year(db: Session, year_id: int) -> BookYear:
    y = db.get(BookYear, year_id)
    if not y:
        raise not_found("Boekjaar")
    return y


@router.get("/book-years")
def list_years(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return money_json([_year_out(db, y) for y in reversed(svc.all_years(db))])


@router.post("/book-years", status_code=201)
def create_year(data: YearIn, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    y = svc.create_year(db, data.start_date, data.end_date, data.name, data.vat_frequency, ctx.user.id)
    db.commit()
    return money_json(_year_out(db, y, detail=True))


@router.get("/book-years/{year_id}")
def get_year(year_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return money_json(_year_out(db, _load_year(db, year_id), detail=True))


@router.post("/book-years/{year_id}/close")
def close_year(year_id: int, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    y = db.scalar(select(BookYear).where(BookYear.id == year_id).with_for_update())
    if not y:
        raise not_found("Boekjaar")
    svc.close_year(db, y, ctx.user.id)
    db.commit()
    return money_json(_year_out(db, y, detail=True))


@router.post("/book-years/{year_id}/reopen")
def reopen_year(year_id: int, data: ReasonIn, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    y = db.scalar(select(BookYear).where(BookYear.id == year_id).with_for_update())
    if not y:
        raise not_found("Boekjaar")
    svc.reopen_year(db, y, data.reason, ctx.user.id)
    db.commit()
    return money_json(_year_out(db, y, detail=True))


@router.get("/vat-periods")
def list_vat_periods(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return money_json([_period_out(db, p) for p in db.scalars(select(VatPeriod).order_by(VatPeriod.start_date.desc()))])


@router.post("/vat-periods/{period_id}/file")
def file_period(period_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    p = db.scalar(select(VatPeriod).where(VatPeriod.id == period_id).with_for_update())
    if not p:
        raise not_found("Btw-tijdvak")
    svc.file_vat_period(db, p, ctx.user.id)
    db.commit()
    return money_json(_period_out(db, p))


@router.post("/vat-periods/{period_id}/reopen")
def reopen_period(period_id: int, data: ReasonIn, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    p = db.scalar(select(VatPeriod).where(VatPeriod.id == period_id).with_for_update())
    if not p:
        raise not_found("Btw-tijdvak")
    svc.reopen_vat_period(db, p, data.reason, ctx.user.id)
    db.commit()
    return money_json(_period_out(db, p))


@router.post("/vat-periods/frequency")
def change_frequency(data: FrequencyIn, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    n = svc.set_frequency(db, data.start_date, data.frequency, ctx.user.id)
    db.commit()
    if n == 0:
        raise AppError(422, "nothing", "Er zijn geen nieuwe tijdvakken gemaakt.")
    return {"created": n}
