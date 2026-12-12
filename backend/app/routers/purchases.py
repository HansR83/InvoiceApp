from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.db import get_db
from app.deps import FINANCE_WRITE, AuthContext, require_any, require_roles
from app.models.crm import Relation
from app.models.documents import StoredDocument
from app.models.items import Item
from app.models.journal import JournalEntry
from app.models.purchases import PurchaseInvoice, PurchaseInvoiceLine, PurchasePayment, PurchaseStatus
from app.models.vat import VatRate
from app.schemas import MessageOut, Page
from app.schemas.purchases import (
    PurchaseIn, PurchaseListItem, PurchaseOut, PurchasePaymentIn, PurchasePaymentOut,
)
from app.services import audit, documents, storage
from app.services import purchases as svc
from app.services.company import get_company

router = APIRouter(prefix="/purchase-invoices", tags=["purchases"])
require_finance = require_roles(*FINANCE_WRITE)
OPEN = [PurchaseStatus.OPEN, PurchaseStatus.PARTIALLY_PAID]
UPLOAD_TYPES = {"application/pdf", "image/png", "image/jpeg", "image/webp"}


def _load(db: Session, invoice_id: int, lock: bool = False) -> PurchaseInvoice:
    stmt = select(PurchaseInvoice).where(PurchaseInvoice.id == invoice_id)
    if lock:
        stmt = stmt.with_for_update()
    inv = db.scalar(stmt)
    if not inv:
        raise not_found("Inkoopfactuur")
    return inv


def _list_item(inv: PurchaseInvoice, name: str) -> PurchaseListItem:
    return PurchaseListItem.model_validate({
        **{k: getattr(inv, k) for k in PurchaseListItem.model_fields if hasattr(inv, k)},
        "relation_name": name, "open_amount": inv.open_amount, "has_document": inv.document_id is not None,
        "overdue": inv.status in OPEN and inv.due_date < date.today(),
    })


def _out(db: Session, inv: PurchaseInvoice) -> PurchaseOut:
    rel = db.get(Relation, inv.relation_id)
    base = _list_item(inv, rel.name if rel else "")
    out = PurchaseOut.model_validate({
        **base.model_dump(), "document_id": inv.document_id, "booked_at": inv.booked_at, "created_at": inv.created_at,
        "lines": inv.lines,
    })
    if inv.document_id:
        out.document_mime = db.scalar(select(StoredDocument.mime_type).where(StoredDocument.id == inv.document_id))
    out.payments = [PurchasePaymentOut.model_validate(p) for p in db.scalars(
        select(PurchasePayment).where(PurchasePayment.invoice_id == inv.id).order_by(PurchasePayment.payment_date, PurchasePayment.id))]
    out.journal_entry_id = db.scalar(select(JournalEntry.id).where(JournalEntry.source_type == "purchase_invoice",
                                                                   JournalEntry.source_id == inv.id).limit(1))
    if not inv.is_booked:
        try:
            out.problems = svc.book_problems(db, inv)
        except AppError as e:
            out.problems = [e.detail["message"]]
    return out


def _apply(db: Session, inv: PurchaseInvoice, data: PurchaseIn) -> None:
    rel = db.get(Relation, data.relation_id)
    if not rel or not rel.is_supplier:
        raise AppError(422, "bad_relation", "Kies een relatie die leverancier is.")
    known = set(db.scalars(select(VatRate.code)))
    for i, l in enumerate(data.lines, start=1):
        if l.vat_code not in known or (l.reverse_rate_code and l.reverse_rate_code not in known):
            raise AppError(422, "unknown_vat", f"Regel {i}: onbekende btw-code.")
        if l.item_id and not db.get(Item, l.item_id):
            raise AppError(422, "unknown_item", f"Regel {i}: onbekend artikel.")
    dup = db.scalar(select(PurchaseInvoice.id).where(PurchaseInvoice.relation_id == rel.id,
                                                     PurchaseInvoice.supplier_invoice_number == data.supplier_invoice_number,
                                                     PurchaseInvoice.id != (inv.id or 0)))
    if dup:
        raise AppError(409, "duplicate", f"Factuur {data.supplier_invoice_number} van {rel.name} is al ingevoerd.")
    term = rel.payment_term_days if rel.payment_term_days is not None else get_company(db).default_payment_term_days
    inv.relation_id = rel.id
    inv.supplier_invoice_number = data.supplier_invoice_number
    inv.invoice_date = data.invoice_date
    inv.due_date = data.due_date or data.invoice_date + timedelta(days=term)
    inv.description = data.description
    inv.lines = [PurchaseInvoiceLine(position=i, description=l.description, net_amount=l.net_amount, vat_code=l.vat_code,
                                     reverse_rate_code=l.reverse_rate_code, vat_amount=l.vat_amount or 0,
                                     vat_override=l.vat_amount is not None, account_id=l.account_id, item_id=l.item_id,
                                     quantity=l.quantity)
                 for i, l in enumerate(data.lines)]
    if inv.id is None:
        db.add(inv)
    svc.recalculate(db, inv)
    try:
        db.flush()
    except IntegrityError:
        raise AppError(409, "duplicate", f"Factuur {data.supplier_invoice_number} van {rel.name} is al ingevoerd.")


@router.get("", response_model=Page[PurchaseListItem])
def list_purchases(_: AuthContext = Depends(require_any), db: Session = Depends(get_db),
                   q: str | None = Query(None, max_length=100), status: PurchaseStatus | None = None,
                   relation_id: int | None = None, open_only: bool = False, overdue: bool = False,
                   page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    stmt = select(PurchaseInvoice, Relation.name).join(Relation, Relation.id == PurchaseInvoice.relation_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(PurchaseInvoice.supplier_invoice_number.ilike(like), Relation.name.ilike(like),
                              PurchaseInvoice.description.ilike(like)))
    if status:
        stmt = stmt.where(PurchaseInvoice.status == status)
    if relation_id:
        stmt = stmt.where(PurchaseInvoice.relation_id == relation_id)
    if open_only or overdue:
        stmt = stmt.where(PurchaseInvoice.status.in_(OPEN))
    if overdue:
        stmt = stmt.where(PurchaseInvoice.due_date < date.today())
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(PurchaseInvoice.status == PurchaseStatus.CONCEPT, PurchaseInvoice.invoice_date.desc(),
                                    PurchaseInvoice.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page[PurchaseListItem](items=[_list_item(inv, name) for inv, name in rows], total=total, page=page, page_size=page_size)


@router.get("/open", response_model=list[PurchaseListItem])
def open_payables(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    invs = svc.open_payables(db)
    names = dict(db.execute(select(Relation.id, Relation.name).where(Relation.id.in_([i.relation_id for i in invs]))).all())
    return [_list_item(i, names.get(i.relation_id, "")) for i in invs]


@router.post("", response_model=PurchaseOut, status_code=201)
def create(data: PurchaseIn, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = PurchaseInvoice(status=PurchaseStatus.CONCEPT, created_by=ctx.user.id)
    _apply(db, inv, data)
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="purchase_invoice", entity_id=inv.id,
                 new=audit.snapshot(inv), ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, inv.id))


@router.get("/{invoice_id}", response_model=PurchaseOut)
def get(invoice_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return _out(db, _load(db, invoice_id))


@router.put("/{invoice_id}", response_model=PurchaseOut)
def update(invoice_id: int, data: PurchaseIn, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    if inv.is_booked:
        raise AppError(409, "bewaarplicht", "Een geboekte inkoopfactuur kan niet meer worden gewijzigd. Corrigeer met een creditnota van de leverancier of een memoriaalboeking.")
    before = audit.snapshot(inv)
    _apply(db, inv, data)
    old, new = audit.diff(before, audit.snapshot(inv))
    audit.record(db, user_id=ctx.user.id, action="update", entity_type="purchase_invoice", entity_id=inv.id, old=old, new=new, ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, inv.id))


@router.delete("/{invoice_id}", response_model=MessageOut)
def delete(invoice_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    if inv.is_booked:
        raise AppError(409, "bewaarplicht", "Een geboekte inkoopfactuur kan nooit worden verwijderd (bewaarplicht).")
    audit.record(db, user_id=ctx.user.id, action="delete", entity_type="purchase_invoice", entity_id=inv.id,
                 old=audit.snapshot(inv), ip=ctx.ip)
    db.delete(inv)
    db.commit()
    return MessageOut(message="Concept verwijderd.")


@router.post("/{invoice_id}/document", response_model=PurchaseOut)
async def upload_document(invoice_id: int, file: UploadFile = File(...), ctx: AuthContext = Depends(require_finance),
                          db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    if inv.is_booked and inv.document_id:
        raise AppError(409, "bewaarplicht", "Het origineel van een geboekte factuur kan niet worden vervangen (bewaarplicht).")
    data = await file.read()
    mime = storage.validate_upload(data, UPLOAD_TYPES)
    name = (file.filename or f"inkoopfactuur.{storage.EXTENSIONS[mime]}").replace("/", "_").replace("\\", "_")[:200]
    doc = documents.store(db, "purchase_upload", name, data, mime, ctx.user.id)
    # A booked invoice may still get its original attached once; the database refuses replacing it.
    inv.document_id = doc.id
    audit.record(db, user_id=ctx.user.id, action="upload", entity_type="purchase_invoice", entity_id=inv.id,
                 new={"document": name, "sha256": doc.sha256}, ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, inv.id))


@router.get("/{invoice_id}/document")
def get_document(invoice_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id)
    doc = db.get(StoredDocument, inv.document_id) if inv.document_id else None
    if not doc:
        raise not_found("Document")
    return Response(doc.data, media_type=doc.mime_type, headers={"Content-Disposition": f'inline; filename="{doc.filename}"',
                                                                  "X-Content-Type-Options": "nosniff"})


@router.post("/{invoice_id}/book", response_model=PurchaseOut)
def book(invoice_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    before = audit.snapshot(inv)
    svc.book(db, inv, ctx.user.id)
    old, new = audit.diff(before, audit.snapshot(inv))
    audit.record(db, user_id=ctx.user.id, action="finalize", entity_type="purchase_invoice", entity_id=inv.id,
                 old=old, new=new, ip=ctx.ip, note=f"Geboekt: {inv.supplier_invoice_number}")
    db.commit()
    return _out(db, _load(db, inv.id))


@router.post("/{invoice_id}/payments", response_model=PurchaseOut, status_code=201)
def add_payment(invoice_id: int, data: PurchasePaymentIn, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    p = svc.register_payment(db, inv, PurchasePayment(**data.model_dump()), ctx.user.id)
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="purchase_payment", entity_id=p.id,
                 new=audit.snapshot(p), ip=ctx.ip, note=f"Inkoopfactuur {inv.supplier_invoice_number}")
    db.commit()
    return _out(db, _load(db, inv.id))


@router.post("/{invoice_id}/payments/{payment_id}/reverse", response_model=PurchaseOut)
def reverse_payment(invoice_id: int, payment_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    orig = db.get(PurchasePayment, payment_id)
    if not orig or orig.invoice_id != inv.id:
        raise not_found("Betaling")
    if orig.reverses_payment_id or db.scalar(select(PurchasePayment.id).where(PurchasePayment.reverses_payment_id == orig.id)):
        raise AppError(409, "already_reversed", "Deze betaling is al tegengeboekt.")
    rev = PurchasePayment(payment_date=date.today(), amount=-orig.amount, method=orig.method,
                          reference=f"Tegenboeking betaling {orig.id}", reverses_payment_id=orig.id)
    svc.register_payment(db, inv, rev, ctx.user.id)
    audit.record(db, user_id=ctx.user.id, action="reverse", entity_type="purchase_payment", entity_id=orig.id,
                 new=audit.snapshot(rev), ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, inv.id))
