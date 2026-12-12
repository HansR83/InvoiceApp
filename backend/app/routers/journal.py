from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.db import get_db
from app.deps import FINANCE_WRITE, AuthContext, require_any, require_roles
from app.models.crm import Relation
from app.models.journal import Journal, JournalEntry, JournalLine
from app.models.ledger import LedgerAccount
from app.models.purchases import PurchasePayment
from app.models.sales import SalesPayment
from app.schemas import Page
from app.schemas.journal import JournalEntryOut, JournalLineOut, MemorialIn, ReverseIn
from app.services import audit
from app.services import journal as jr

router = APIRouter(prefix="/journal-entries", tags=["journal"])
require_finance = require_roles(*FINANCE_WRITE)


def source_link(db: Session, source_type: str | None, source_id: int | None) -> str | None:
    if not source_type or not source_id:
        return None
    if source_type == "sales_invoice":
        return f"/facturen/{source_id}"
    if source_type == "sales_payment":
        inv = db.scalar(select(SalesPayment.invoice_id).where(SalesPayment.id == source_id))
        return f"/facturen/{inv}" if inv else None
    if source_type == "purchase_invoice":
        return f"/inkoop/{source_id}"
    if source_type == "purchase_payment":
        inv = db.scalar(select(PurchasePayment.invoice_id).where(PurchasePayment.id == source_id))
        return f"/inkoop/{inv}" if inv else None
    return None


def _out(db: Session, e: JournalEntry, with_lines: bool = True) -> JournalEntryOut:
    out = JournalEntryOut.model_validate(e, from_attributes=True)
    out.lines = []
    out.total = sum((l.debit for l in e.lines), start=out.total)
    out.source_link = source_link(db, e.source_type, e.source_id)
    out.relation_name = db.scalar(select(Relation.name).where(Relation.id == e.relation_id)) if e.relation_id else None
    out.reversed_by_id = db.scalar(select(JournalEntry.id).where(JournalEntry.reverses_entry_id == e.id))
    if with_lines:
        accs = {a.id: a for a in db.scalars(select(LedgerAccount).where(LedgerAccount.id.in_([l.account_id for l in e.lines])))}
        out.lines = [JournalLineOut.model_validate(l).model_copy(update={"account_code": accs[l.account_id].code,
                                                                         "account_name": accs[l.account_id].name})
                     for l in e.lines]
    return out


@router.get("", response_model=Page[JournalEntryOut])
def list_entries(_: AuthContext = Depends(require_any), db: Session = Depends(get_db),
                 journal: Journal | None = None, q: str | None = Query(None, max_length=100),
                 date_from: date | None = None, date_to: date | None = None, account_id: int | None = None,
                 page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    stmt = select(JournalEntry)
    if journal:
        stmt = stmt.where(JournalEntry.journal == journal)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(JournalEntry.number.ilike(like), JournalEntry.description.ilike(like)))
    if date_from:
        stmt = stmt.where(JournalEntry.entry_date >= date_from)
    if date_to:
        stmt = stmt.where(JournalEntry.entry_date <= date_to)
    if account_id:
        stmt = stmt.where(JournalEntry.id.in_(select(JournalLine.entry_id).where(JournalLine.account_id == account_id)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(JournalEntry.entry_date.desc(), JournalEntry.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return Page[JournalEntryOut](items=[_out(db, e) for e in rows], total=total, page=page, page_size=page_size)


@router.get("/{entry_id}", response_model=JournalEntryOut)
def get_entry(entry_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    e = db.get(JournalEntry, entry_id)
    if not e:
        raise not_found("Boeking")
    return _out(db, e)


@router.post("", response_model=JournalEntryOut, status_code=201)
def create_memorial(data: MemorialIn, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    """Memoriaalboeking: only Boekhouder and Admin, and it must balance."""
    if data.entry_date > date.today():
        raise AppError(422, "future_date", "De boekdatum ligt in de toekomst.")
    for i, l in enumerate(data.lines, start=1):
        acc = db.get(LedgerAccount, l.account_id)
        if not acc or not acc.is_active:
            raise AppError(422, "bad_account", f"Regel {i}: kies een actieve grootboekrekening.")
        if acc.system_role in ("debtors", "creditors") and not l.relation_id:
            raise AppError(422, "relation_required", f"Regel {i}: kies bij {acc.name} ook de relatie.")
        if l.relation_id and not db.get(Relation, l.relation_id):
            raise AppError(422, "bad_relation", f"Regel {i}: onbekende relatie.")
    e = jr.post(db, Journal.MEMORIAL, data.entry_date, data.description,
                [jr.Line(l.account_id, l.debit - l.credit, l.description or data.description, relation_id=l.relation_id)
                 for l in data.lines], ctx.user.id, source_type="memorial")
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="journal_entry", entity_id=e.id,
                 new={"number": e.number, "date": str(e.entry_date), "description": e.description,
                      "lines": [{"account_id": l.account_id, "debit": str(l.debit), "credit": str(l.credit)} for l in e.lines]},
                 ip=ctx.ip)
    db.commit()
    return _out(db, db.get(JournalEntry, e.id))  # type: ignore[arg-type]


@router.post("/{entry_id}/reverse", response_model=JournalEntryOut, status_code=201)
def reverse_entry(entry_id: int, data: ReverseIn, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    e = db.get(JournalEntry, entry_id)
    if not e:
        raise not_found("Boeking")
    if e.journal != Journal.MEMORIAL:
        raise AppError(409, "not_memorial", "Alleen memoriaalboekingen kunnen hier worden tegengeboekt. Corrigeer facturen met een creditfactuur en betalingen met een tegenboeking van de betaling.")
    rev = jr.reverse(db, e, data.entry_date or date.today(), ctx.user.id, data.reason)
    audit.record(db, user_id=ctx.user.id, action="reverse", entity_type="journal_entry", entity_id=e.id,
                 new={"reversal": rev.number}, ip=ctx.ip, note=data.reason)
    db.commit()
    return _out(db, db.get(JournalEntry, rev.id))  # type: ignore[arg-type]
