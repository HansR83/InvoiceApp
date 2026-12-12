import json
from datetime import UTC, date

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, not_found
from app.core.time import utcnow
from app.db import get_db
from app.deps import FINANCE_WRITE, AuthContext, require_any, require_roles
from app.models.crm import CustomerType, Relation, RelationActivity
from app.models.user import Role, User
from app.schemas import MessageOut, Page
from app.schemas.crm import (
    ActivityIn, BalanceSummary, ImportResult, RelationIn, RelationListItem, RelationOut, TimelineItem, TimelineOut,
)
from app.services import audit, vies
from app.services import relations as svc

router = APIRouter(prefix="/relations", tags=["relations"])

CRM_WRITE = (Role.ADMIN, Role.BOEKHOUDER, Role.MEDEWERKER)
require_crm_write = require_roles(*CRM_WRITE)
require_finance = require_roles(*FINANCE_WRITE)


def _load(db: Session, relation_id: int) -> Relation:
    rel = db.scalar(select(Relation).where(Relation.id == relation_id)
                    .options(selectinload(Relation.addresses), selectinload(Relation.contacts)))
    if not rel:
        raise not_found("Relatie")
    return rel


def _list_item(rel: Relation) -> RelationListItem:
    item = RelationListItem.model_validate(rel, from_attributes=True)
    a = svc.billing_address(rel)
    item.city = a.city if a else ""
    return item


def _out(db: Session, rel: Relation) -> RelationOut:
    base = _list_item(rel).model_dump()
    out = RelationOut.model_validate({**{k: getattr(rel, k) for k in RelationOut.model_fields if hasattr(rel, k)}, **base,
                                      "has_financial_records": svc.has_financial_records(db, rel.id)})
    return out


def _check_code(db: Session, code: str | None, exclude_id: int | None = None) -> None:
    if not code:
        return
    stmt = select(Relation.id).where(Relation.code == code)
    if exclude_id:
        stmt = stmt.where(Relation.id != exclude_id)
    if db.scalar(stmt):
        raise AppError(409, "code_taken", f"Relatiecode {code} is al in gebruik.")


def _filtered(q: str | None, role: str | None, tag: str | None, country: str | None,
              customer_type: CustomerType | None, active: bool | None):
    stmt = select(Relation)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Relation.name.ilike(like), Relation.email.ilike(like), Relation.code.ilike(like),
                              Relation.kvk_number.ilike(like), Relation.vat_number.ilike(like),
                              cast(Relation.tags, String).ilike(like)))
    if role == "customer":
        stmt = stmt.where(Relation.is_customer.is_(True))
    elif role == "supplier":
        stmt = stmt.where(Relation.is_supplier.is_(True))
    if tag:
        stmt = stmt.where(Relation.tags.any(tag.lower()))
    if country:
        stmt = stmt.where(Relation.country == country.upper())
    if customer_type:
        stmt = stmt.where(Relation.customer_type == customer_type)
    if active is not None:
        stmt = stmt.where(Relation.is_active.is_(active))
    return stmt


@router.get("", response_model=Page[RelationListItem])
def list_relations(
    _: AuthContext = Depends(require_any), db: Session = Depends(get_db),
    q: str | None = Query(None, max_length=100), role: str | None = Query(None, pattern="^(customer|supplier)$"),
    tag: str | None = None, country: str | None = Query(None, max_length=2),
    customer_type: CustomerType | None = None, active: bool | None = True,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
):
    stmt = _filtered(q, role, tag, country, customer_type, active)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.options(selectinload(Relation.addresses)).order_by(func.lower(Relation.name))
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return Page[RelationListItem](items=[_list_item(r) for r in rows], total=total, page=page, page_size=page_size)


@router.get("/tags", response_model=list[str])
def list_tags(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    rows = db.execute(select(func.unnest(Relation.tags).label("t")).distinct().order_by("t")).scalars().all()
    return list(rows)


@router.get("/export.csv")
def export_csv(
    ctx: AuthContext = Depends(require_any), db: Session = Depends(get_db),
    q: str | None = None, role: str | None = None, tag: str | None = None, country: str | None = None,
    customer_type: CustomerType | None = None, active: bool | None = None,
):
    rows = db.scalars(_filtered(q, role, tag, country, customer_type, active)
                      .options(selectinload(Relation.addresses)).order_by(func.lower(Relation.name))).all()
    audit.record(db, user_id=ctx.user.id, action="export", entity_type="relation", ip=ctx.ip,
                 note=f"CSV-export van {len(rows)} relaties")
    db.commit()
    return Response(svc.to_csv(list(rows)), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="relaties-{date.today():%Y%m%d}.csv"'})


@router.post("/import", response_model=ImportResult)
async def import_csv(file: UploadFile = File(...), dry_run: bool = Query(True),
                     ctx: AuthContext = Depends(require_crm_write), db: Session = Depends(get_db)):
    """All-or-nothing: when any row has an error, nothing is imported."""
    raw = await file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise AppError(413, "file_too_large", "Het CSV-bestand is te groot (maximaal 5 MB).")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    rows, errors = svc.parse_csv(text)
    created = updated = 0
    if not errors:
        seen_codes: set[str] = set()
        for line, data in rows:
            if data.code and data.code in seen_codes:
                errors.append(svc.ImportRowError(row=line, message=f"Relatiecode {data.code} staat dubbel in het bestand."))
                continue
            if data.code:
                seen_codes.add(data.code)
            existing = db.scalar(select(Relation).where(Relation.code == data.code)) if data.code else None
            if existing and existing.anonymized_at:
                errors.append(svc.ImportRowError(row=line, message="Deze relatie is geanonimiseerd en kan niet worden bijgewerkt."))
                continue
            if existing:
                before = svc.full_snapshot(existing)
                svc.apply(existing, data)
                db.flush()
                old, new = audit.diff(before, svc.full_snapshot(existing))
                if new:
                    audit.record(db, user_id=ctx.user.id, action="update", entity_type="relation",
                                 entity_id=existing.id, old=old, new=new, ip=ctx.ip, note="CSV-import")
                updated += 1
            else:
                rel = Relation()
                svc.apply(rel, data)
                db.add(rel)
                db.flush()
                audit.record(db, user_id=ctx.user.id, action="create", entity_type="relation", entity_id=rel.id,
                             new=svc.full_snapshot(rel), ip=ctx.ip, note="CSV-import")
                created += 1
    if errors or dry_run:
        db.rollback()
    else:
        db.commit()
    return ImportResult(dry_run=dry_run or bool(errors), created=created, updated=updated, errors=errors)


@router.post("", response_model=RelationOut, status_code=201)
def create_relation(data: RelationIn, ctx: AuthContext = Depends(require_crm_write), db: Session = Depends(get_db)):
    _check_code(db, data.code)
    rel = Relation()
    svc.apply(rel, data)
    db.add(rel)
    db.flush()
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="relation", entity_id=rel.id,
                 new=svc.full_snapshot(rel), ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, rel.id))


@router.get("/{relation_id}", response_model=RelationOut)
def get_relation(relation_id: int, ctx: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    rel = _load(db, relation_id)
    # AVG access logging: who looked at which person's data.
    if not rel.is_company:
        audit.record(db, user_id=ctx.user.id, action="view", entity_type="relation", entity_id=rel.id, ip=ctx.ip)
        db.commit()
    return _out(db, rel)


@router.put("/{relation_id}", response_model=RelationOut)
def update_relation(relation_id: int, data: RelationIn, ctx: AuthContext = Depends(require_crm_write),
                    db: Session = Depends(get_db)):
    rel = _load(db, relation_id)
    if rel.anonymized_at:
        raise AppError(409, "anonymized", "Deze relatie is geanonimiseerd en kan niet meer worden gewijzigd.")
    _check_code(db, data.code, exclude_id=rel.id)
    before = svc.full_snapshot(rel)
    vat_changed = data.vat_number != rel.vat_number
    svc.apply(rel, data)
    if vat_changed:
        rel.vies_valid = rel.vies_checked_at = rel.vies_name = rel.vies_address = None
    db.flush()
    old, new = audit.diff(before, svc.full_snapshot(rel))
    if new:
        audit.record(db, user_id=ctx.user.id, action="update", entity_type="relation", entity_id=rel.id,
                     old=old, new=new, ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, rel.id))


@router.delete("/{relation_id}", response_model=MessageOut)
def delete_relation(relation_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    rel = _load(db, relation_id)
    if svc.has_financial_records(db, rel.id):
        raise AppError(409, "bewaarplicht",
                       "Deze relatie heeft facturen of boekingen en moet 7 jaar bewaard blijven (bewaarplicht). "
                       "Anonimiseer de relatie in plaats van haar te verwijderen.")
    snap = svc.full_snapshot(rel)
    db.delete(rel)
    audit.record(db, user_id=ctx.user.id, action="delete", entity_type="relation", entity_id=relation_id,
                 old=snap, ip=ctx.ip)
    db.commit()
    return MessageOut(message="Relatie verwijderd.")


@router.post("/{relation_id}/anonymize", response_model=RelationOut)
def anonymize_relation(relation_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    rel = _load(db, relation_id)
    if rel.anonymized_at:
        raise AppError(409, "anonymized", "Deze relatie is al geanonimiseerd.")
    svc.anonymize(db, rel)
    db.flush()
    # The audit entry deliberately does not contain the removed personal data.
    audit.record(db, user_id=ctx.user.id, action="anonymize", entity_type="relation", entity_id=rel.id, ip=ctx.ip,
                 note="Persoonsgegevens geanonimiseerd op verzoek (AVG)")
    db.commit()
    return _out(db, _load(db, rel.id))


@router.get("/{relation_id}/gdpr-export")
def gdpr_export(relation_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    rel = _load(db, relation_id)
    data = svc.gdpr_export(db, rel)
    audit.record(db, user_id=ctx.user.id, action="export", entity_type="relation", entity_id=rel.id, ip=ctx.ip,
                 note="AVG-export persoonsgegevens")
    db.commit()
    return Response(json.dumps(data, ensure_ascii=False, indent=2, default=str), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="avg-export-relatie-{rel.id}.json"'})


@router.post("/{relation_id}/vies-check", response_model=RelationOut)
def vies_check(relation_id: int, ctx: AuthContext = Depends(require_crm_write), db: Session = Depends(get_db)):
    rel = _load(db, relation_id)
    if not rel.vat_number:
        raise AppError(422, "no_vat_number", "Deze relatie heeft geen btw-nummer.")
    result = vies.check_vat(rel.vat_number)
    before = {"vies_valid": rel.vies_valid}
    rel.vies_valid, rel.vies_name, rel.vies_address = result.valid, result.name, result.address
    rel.vies_checked_at = utcnow()
    audit.record(db, user_id=ctx.user.id, action="vies_check", entity_type="relation", entity_id=rel.id,
                 old=before, new={"vies_valid": result.valid, "vat_number": rel.vat_number}, ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, rel.id))


# ---- Timeline ------------------------------------------------------------------
KIND_LABEL = {"note": "Notitie", "call": "Telefoongesprek", "email": "E-mail", "meeting": "Afspraak"}

# Later phases register providers that add invoices, payments and balances.
TIMELINE_PROVIDERS: list = []
BALANCE_PROVIDERS: list = []


@router.get("/{relation_id}/timeline", response_model=TimelineOut)
def timeline(relation_id: int, ctx: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    _load(db, relation_id)
    rows = db.execute(select(RelationActivity, User.email).outerjoin(User, User.id == RelationActivity.user_id)
                      .where(RelationActivity.relation_id == relation_id)).all()
    can_edit = ctx.user.role in CRM_WRITE
    items = [TimelineItem(type=a.kind.value, id=a.id, occurred_at=a.occurred_at,
                          title=a.subject or KIND_LABEL[a.kind.value], body=a.body, user_email=email, editable=can_edit)
             for a, email in rows]
    for provider in TIMELINE_PROVIDERS:
        items.extend(provider(db, relation_id))
    items.sort(key=lambda i: i.occurred_at, reverse=True)
    balance = BalanceSummary()
    for provider in BALANCE_PROVIDERS:
        balance = provider(db, relation_id, balance)
    return TimelineOut(items=items, balance=balance)


@router.post("/{relation_id}/activities", response_model=TimelineItem, status_code=201)
def add_activity(relation_id: int, data: ActivityIn, ctx: AuthContext = Depends(require_crm_write),
                 db: Session = Depends(get_db)):
    rel = _load(db, relation_id)
    if rel.anonymized_at:
        raise AppError(409, "anonymized", "Deze relatie is geanonimiseerd.")
    when = data.occurred_at or utcnow()
    if when.tzinfo is None:  # naive input is taken as UTC
        when = when.replace(tzinfo=UTC)
    act = RelationActivity(relation_id=relation_id, kind=data.kind, occurred_at=when,
                           subject=data.subject, body=data.body, user_id=ctx.user.id)
    db.add(act)
    db.flush()
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="relation_activity", entity_id=act.id,
                 new=audit.snapshot(act), ip=ctx.ip)
    db.commit()
    return TimelineItem(type=act.kind.value, id=act.id, occurred_at=act.occurred_at,
                        title=act.subject or KIND_LABEL[act.kind.value], body=act.body, user_email=ctx.user.email,
                        editable=True)


@router.delete("/{relation_id}/activities/{activity_id}", response_model=MessageOut)
def delete_activity(relation_id: int, activity_id: int, ctx: AuthContext = Depends(require_crm_write),
                    db: Session = Depends(get_db)):
    act = db.get(RelationActivity, activity_id)
    if not act or act.relation_id != relation_id:
        raise not_found("Activiteit")
    audit.record(db, user_id=ctx.user.id, action="delete", entity_type="relation_activity", entity_id=act.id,
                 old=audit.snapshot(act), ip=ctx.ip)
    db.delete(act)
    db.commit()
    return MessageOut(message="Activiteit verwijderd.")

