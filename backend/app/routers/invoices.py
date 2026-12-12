from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import nlformat as fmt
from app.core.errors import AppError, not_found
from app.core.time import utcnow
from app.db import get_db
from app.deps import FINANCE_WRITE, AuthContext, require_any, require_roles
from app.models.crm import Relation
from app.models.documents import StoredDocument
from app.models.items import Item
from app.models.sales import (
    InvoiceKind, InvoiceReminder, InvoiceStatus, InvoiceTemplate, ReminderTemplate, SalesInvoice, SalesInvoiceLine,
    SalesPayment,
)
from app.models.user import Role
from app.models.vat import VatRate
from app.schemas import MessageOut, Page
from app.schemas.sales import EmailIn, InvoiceIn, InvoiceListItem, InvoiceOut, PaymentIn, PaymentOut, ReminderIn
from app.services import audit, documents
from app.services import sales as svc
from app.services.company import get_company
from app.services.mailer import MailNotConfigured, send_mail
from app.services.relations import billing_address

router = APIRouter(tags=["invoices"])
require_draft = require_roles(Role.ADMIN, Role.BOEKHOUDER, Role.MEDEWERKER)
require_finance = require_roles(*FINANCE_WRITE)


def _load(db: Session, invoice_id: int, lock: bool = False) -> SalesInvoice:
    stmt = select(SalesInvoice).where(SalesInvoice.id == invoice_id).options(selectinload(SalesInvoice.lines))
    if lock:
        stmt = stmt.with_for_update()
    inv = db.scalar(stmt)
    if not inv:
        raise not_found("Factuur")
    return inv


def _reminder_levels(db: Session, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = db.execute(select(InvoiceReminder.invoice_id, func.max(InvoiceReminder.level))
                      .where(InvoiceReminder.invoice_id.in_(ids)).group_by(InvoiceReminder.invoice_id)).all()
    return dict(rows)


def _list_item(inv: SalesInvoice, name: str, level: int = 0) -> InvoiceListItem:
    item = InvoiceListItem.model_validate(inv, from_attributes=True)
    item.relation_name = name
    item.open_amount = inv.open_amount
    item.overdue = (inv.kind == InvoiceKind.INVOICE and inv.status in
                    (InvoiceStatus.FINAL, InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID) and inv.due_date < date.today())
    item.reminder_level = level
    return item


def _out(db: Session, inv: SalesInvoice) -> InvoiceOut:
    rel = db.get(Relation, inv.relation_id)
    base = _list_item(inv, rel.name if rel else "", _reminder_levels(db, [inv.id]).get(inv.id, 0))
    out = InvoiceOut.model_validate({**{k: getattr(inv, k) for k in InvoiceOut.model_fields if hasattr(inv, k) and k not in base.model_fields},
                                     **base.model_dump(), "lines": inv.lines})
    out.payments = [PaymentOut.model_validate(p) for p in db.scalars(
        select(SalesPayment).where(SalesPayment.invoice_id == inv.id).order_by(SalesPayment.payment_date, SalesPayment.id))]
    out.reminders = db.scalars(select(InvoiceReminder).where(InvoiceReminder.invoice_id == inv.id)
                               .order_by(InvoiceReminder.sent_at)).all()  # type: ignore[assignment]
    credits = db.scalars(select(SalesInvoice).where(SalesInvoice.credited_invoice_id == inv.id).order_by(SalesInvoice.id)).all()
    out.credit_notes = [_list_item(c, base.relation_name) for c in credits]
    if inv.credited_invoice_id:
        orig = db.get(SalesInvoice, inv.credited_invoice_id)
        out.credited_invoice_number = orig.number if orig else None
    if inv.snapshot:
        out.vat_texts = inv.snapshot.get("vat_texts", [])
    elif inv.lines:
        try:
            out.vat_texts = svc.build_snapshot(db, inv)["vat_texts"]
        except AppError:
            pass
    if not inv.is_final:
        out.problems = svc.finalize_problems(db, inv)
    return out


def _apply(db: Session, inv: SalesInvoice, data: InvoiceIn) -> None:
    rel = db.get(Relation, data.relation_id)
    if not rel or not rel.is_customer:
        raise AppError(422, "bad_relation", "Kies een relatie die klant is.")
    if rel.anonymized_at:
        raise AppError(422, "anonymized", "Deze relatie is geanonimiseerd.")
    if data.template_id and not db.get(InvoiceTemplate, data.template_id):
        raise AppError(422, "bad_template", "Onbekend factuursjabloon.")
    known_codes = set(db.scalars(select(VatRate.code)))
    for i, l in enumerate(data.lines, start=1):
        if l.vat_code not in known_codes:
            raise AppError(422, "unknown_vat", f"Regel {i}: onbekende btw-code {l.vat_code}.")
        if l.item_id and not db.get(Item, l.item_id):
            raise AppError(422, "unknown_item", f"Regel {i}: onbekend artikel.")
    company = get_company(db)
    inv.relation_id = rel.id
    inv.invoice_date = data.invoice_date
    inv.supply_date = data.supply_date
    inv.payment_term_days = data.payment_term_days if data.payment_term_days is not None else svc.payment_term(rel, company)
    inv.reference, inv.intro_text, inv.footer_text, inv.template_id = data.reference, data.intro_text, data.footer_text, data.template_id
    inv.lines = [SalesInvoiceLine(position=i, **l.model_dump()) for i, l in enumerate(data.lines)]
    if inv.id is None:
        db.add(inv)
    db.flush()
    svc.recalculate(db, inv)


@router.get("/invoices", response_model=Page[InvoiceListItem])
def list_invoices(
    _: AuthContext = Depends(require_any), db: Session = Depends(get_db),
    q: str | None = Query(None, max_length=100), status: InvoiceStatus | None = None, kind: InvoiceKind | None = None,
    relation_id: int | None = None, overdue: bool = False, open_only: bool = False,
    date_from: date | None = None, date_to: date | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
):
    stmt = select(SalesInvoice, Relation.name).join(Relation, Relation.id == SalesInvoice.relation_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(SalesInvoice.number.ilike(like), Relation.name.ilike(like), SalesInvoice.reference.ilike(like)))
    if status:
        stmt = stmt.where(SalesInvoice.status == status)
    if kind:
        stmt = stmt.where(SalesInvoice.kind == kind)
    if relation_id:
        stmt = stmt.where(SalesInvoice.relation_id == relation_id)
    open_statuses = [InvoiceStatus.FINAL, InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID]
    if overdue:
        stmt = stmt.where(SalesInvoice.kind == InvoiceKind.INVOICE, SalesInvoice.status.in_(open_statuses),
                          SalesInvoice.due_date < date.today())
    if open_only:
        stmt = stmt.where(SalesInvoice.status.in_(open_statuses))
    if date_from:
        stmt = stmt.where(SalesInvoice.invoice_date >= date_from)
    if date_to:
        stmt = stmt.where(SalesInvoice.invoice_date <= date_to)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(SalesInvoice.status == InvoiceStatus.CONCEPT, SalesInvoice.invoice_date.desc(),
                                    SalesInvoice.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    levels = _reminder_levels(db, [inv.id for inv, _ in rows])
    return Page[InvoiceListItem](items=[_list_item(inv, name, levels.get(inv.id, 0)) for inv, name in rows],
                                 total=total, page=page, page_size=page_size)


@router.post("/invoices", response_model=InvoiceOut, status_code=201)
def create_invoice(data: InvoiceIn, ctx: AuthContext = Depends(require_draft), db: Session = Depends(get_db)):
    inv = SalesInvoice(kind=InvoiceKind.INVOICE, status=InvoiceStatus.CONCEPT, created_by=ctx.user.id,
                       due_date=data.invoice_date)
    _apply(db, inv, data)
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="sales_invoice", entity_id=inv.id,
                 new=audit.snapshot(inv), ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, inv.id))


@router.get("/invoices/overdue", response_model=list[InvoiceListItem])
def overdue(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    invs = svc.overdue_invoices(db)
    names = dict(db.execute(select(Relation.id, Relation.name).where(Relation.id.in_([i.relation_id for i in invs]))).all())
    levels = _reminder_levels(db, [i.id for i in invs])
    return [_list_item(i, names.get(i.relation_id, ""), levels.get(i.id, 0)) for i in invs]


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return _out(db, _load(db, invoice_id))


@router.put("/invoices/{invoice_id}", response_model=InvoiceOut)
def update_invoice(invoice_id: int, data: InvoiceIn, ctx: AuthContext = Depends(require_draft), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    if inv.is_final:
        raise AppError(409, "immutable", "Een definitieve factuur kan niet worden gewijzigd. Maak een creditfactuur.")
    before = audit.snapshot(inv)
    _apply(db, inv, data)
    old, new = audit.diff(before, audit.snapshot(inv))
    audit.record(db, user_id=ctx.user.id, action="update", entity_type="sales_invoice", entity_id=inv.id,
                 old=old, new={**new, "lines": [l.model_dump(mode="json") for l in data.lines]}, ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, inv.id))


@router.delete("/invoices/{invoice_id}", response_model=MessageOut)
def delete_invoice(invoice_id: int, ctx: AuthContext = Depends(require_draft), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    if inv.is_final:
        raise AppError(409, "bewaarplicht", "Een definitieve factuur kan nooit worden verwijderd (bewaarplicht). "
                                             "Corrigeer haar met een creditfactuur.")
    audit.record(db, user_id=ctx.user.id, action="delete", entity_type="sales_invoice", entity_id=inv.id,
                 old=audit.snapshot(inv), ip=ctx.ip)
    db.delete(inv)
    db.commit()
    return MessageOut(message="Concept verwijderd.")


@router.post("/invoices/{invoice_id}/finalize", response_model=InvoiceOut)
def finalize(invoice_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    svc.finalize(db, inv, ctx.user.id, ctx.ip)
    db.commit()
    return _out(db, _load(db, inv.id))


@router.get("/invoices/{invoice_id}/pdf")
def pdf(invoice_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    """Finalized: the stored, exact PDF. Concept: a fresh preview marked CONCEPT."""
    inv = _load(db, invoice_id)
    if inv.pdf_document_id:
        doc = db.get(StoredDocument, inv.pdf_document_id)
        assert doc is not None
        data, name = doc.data, doc.filename
    else:
        data, name = svc.render_pdf(db, inv), f"concept-factuur-{inv.id}.pdf"
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}"'})


def _recipient(db: Session, inv: SalesInvoice, override: str | None) -> str:
    rel = db.get(Relation, inv.relation_id)
    to = override or (rel.invoice_email or rel.email if rel else None)
    if not to:
        raise AppError(422, "no_email", "Deze klant heeft geen e-mailadres. Vul er een in.")
    return to


@router.post("/invoices/{invoice_id}/email", response_model=InvoiceOut)
def email_invoice(invoice_id: int, data: EmailIn, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    if not inv.is_final or not inv.pdf_document_id:
        raise AppError(409, "not_final", "Maak de factuur eerst definitief.")
    to = _recipient(db, inv, data.to)
    company = get_company(db)
    doc = db.get(StoredDocument, inv.pdf_document_id)
    assert doc is not None
    label = "creditfactuur" if inv.kind == InvoiceKind.CREDIT else "factuur"
    subject = data.subject or f"{label.capitalize()} {inv.number} van {company.name}"
    body = data.message or (f"Geachte heer/mevrouw,\n\nIn de bijlage vindt u {label} {inv.number} van "
                            f"{fmt.dmy(inv.invoice_date)} voor een bedrag van {fmt.money(inv.total_gross)}.\n\n"
                            f"Met vriendelijke groet,\n{company.name}")
    try:
        send_mail(to, subject, body, attachments=[(doc.filename, doc.data, "application/pdf")])
    except MailNotConfigured:
        raise AppError(503, "smtp_disabled", "E-mail is niet geconfigureerd (SMTP). Download de PDF en verstuur hem zelf.")
    except OSError:
        raise AppError(502, "mail_failed", "De e-mail kon niet worden verzonden. Probeer het later opnieuw.")
    _mark_sent(db, inv, ctx, f"E-mail naar {to}")
    db.commit()
    return _out(db, _load(db, inv.id))


def _mark_sent(db: Session, inv: SalesInvoice, ctx: AuthContext, note: str) -> None:
    if inv.sent_at is None:
        inv.sent_at = utcnow()
        svc.refresh_status(inv)
    audit.record(db, user_id=ctx.user.id, action="send", entity_type="sales_invoice", entity_id=inv.id, ip=ctx.ip, note=note)


@router.post("/invoices/{invoice_id}/mark-sent", response_model=InvoiceOut)
def mark_sent(invoice_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    if not inv.is_final:
        raise AppError(409, "not_final", "Maak de factuur eerst definitief.")
    _mark_sent(db, inv, ctx, "Handmatig als verzonden gemarkeerd")
    db.commit()
    return _out(db, _load(db, inv.id))


@router.post("/invoices/{invoice_id}/payments", response_model=InvoiceOut, status_code=201)
def add_payment(invoice_id: int, data: PaymentIn, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    p = svc.register_payment(db, inv, SalesPayment(**data.model_dump()), ctx.user.id)
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="sales_payment", entity_id=p.id,
                 new=audit.snapshot(p), ip=ctx.ip, note=f"Factuur {inv.number}")
    db.commit()
    return _out(db, _load(db, inv.id))


@router.post("/invoices/{invoice_id}/payments/{payment_id}/reverse", response_model=InvoiceOut)
def reverse_payment(invoice_id: int, payment_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    orig = db.get(SalesPayment, payment_id)
    if not orig or orig.invoice_id != inv.id:
        raise not_found("Betaling")
    if orig.reverses_payment_id or db.scalar(select(SalesPayment.id).where(SalesPayment.reverses_payment_id == orig.id)):
        raise AppError(409, "already_reversed", "Deze betaling is al tegengeboekt.")
    rev = SalesPayment(payment_date=date.today(), amount=-orig.amount, method=orig.method,
                       reference=f"Tegenboeking betaling {orig.id}", reverses_payment_id=orig.id)
    svc.register_payment(db, inv, rev, ctx.user.id)
    audit.record(db, user_id=ctx.user.id, action="reverse", entity_type="sales_payment", entity_id=orig.id,
                 new=audit.snapshot(rev), ip=ctx.ip)
    db.commit()
    return _out(db, _load(db, inv.id))


@router.post("/invoices/{invoice_id}/credit", response_model=InvoiceOut, status_code=201)
def credit(invoice_id: int, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    orig = _load(db, invoice_id, lock=True)
    c = svc.create_credit(db, orig, ctx.user.id)
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="sales_invoice", entity_id=c.id,
                 new=audit.snapshot(c), ip=ctx.ip, note=f"Creditfactuur voor {orig.number}")
    db.commit()
    return _out(db, _load(db, c.id))


@router.post("/invoices/{invoice_id}/reminders", response_model=InvoiceOut, status_code=201)
def send_reminder(invoice_id: int, data: ReminderIn, ctx: AuthContext = Depends(require_finance), db: Session = Depends(get_db)):
    inv = _load(db, invoice_id, lock=True)
    if inv.kind != InvoiceKind.INVOICE or inv.status not in (InvoiceStatus.FINAL, InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID):
        raise AppError(409, "not_open", "Er staat niets open op deze factuur.")
    rt = db.get(ReminderTemplate, data.level)
    if not rt:
        raise not_found("Herinneringssjabloon")
    company = get_company(db)
    rel = db.get(Relation, inv.relation_id)
    assert rel is not None
    is_consumer = not rel.is_company
    ctx_vars = {
        "number": inv.number, "invoice_date": fmt.dmy(inv.invoice_date), "due_date": fmt.dmy(inv.due_date),
        "open_amount": fmt.money(inv.open_amount), "total": fmt.money(inv.total_gross), "iban": company.iban,
        "company_name": company.name, "customer_name": rel.name, "is_consumer": is_consumer,
        "collection_costs": fmt.money(fmt.wik_collection_costs(inv.open_amount)),
    }
    try:
        subject = documents.render_text(rt.subject, ctx_vars)
        body = documents.render_text(rt.body, ctx_vars)
    except Exception as exc:  # noqa: BLE001 - user template error
        raise AppError(422, "template_error", f"Fout in het herinneringssjabloon: {exc}")
    tpl = svc.get_template(db, inv.template_id)
    snap = inv.snapshot or {}
    addr = billing_address(rel)
    buyer = snap.get("buyer") or {"name": rel.name, "street": addr.street if addr else "", "postal_code": addr.postal_code if addr else "",
                                  "city": addr.city if addr else "", "country": rel.country}
    doc_data = {"seller": snap.get("seller"), "buyer": dict(buyer, country_name=documents.country_name(buyer["country"])),
                "subject": subject, "body": body, "today": fmt.dmy(date.today()), **ctx_vars,
                "footer": snap.get("footer", ""),
                "logo_data_uri": documents.logo_data_uri(company.logo_path, company.logo_mime) if tpl.show_logo else None}
    pdf_bytes = documents.html_to_pdf(documents.render_reminder_html(doc_data, tpl))
    doc = documents.store(db, "reminder", f"{rt.name.lower().replace(' ', '-')}-{inv.number}.pdf", pdf_bytes,
                          "application/pdf", ctx.user.id)
    emailed_to = None
    if data.send_email:
        emailed_to = _recipient(db, inv, data.to)
        try:
            send_mail(emailed_to, subject, body, attachments=[(doc.filename, pdf_bytes, "application/pdf")])
        except MailNotConfigured:
            raise AppError(503, "smtp_disabled", "E-mail is niet geconfigureerd (SMTP). Download de brief en verstuur hem zelf.")
        except OSError:
            raise AppError(502, "mail_failed", "De e-mail kon niet worden verzonden.")
    rem = InvoiceReminder(invoice_id=inv.id, level=data.level, sent_at=utcnow(), emailed_to=emailed_to,
                          document_id=doc.id, created_by=ctx.user.id)
    db.add(rem)
    audit.record(db, user_id=ctx.user.id, action="reminder", entity_type="sales_invoice", entity_id=inv.id, ip=ctx.ip,
                 note=f"{rt.name}{' per e-mail aan ' + emailed_to if emailed_to else ''}")
    db.commit()
    return _out(db, _load(db, inv.id))


@router.get("/documents/{document_id}")
def get_document(document_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    doc = db.get(StoredDocument, document_id)
    if not doc:
        raise not_found("Document")
    return Response(doc.data, media_type=doc.mime_type,
                    headers={"Content-Disposition": f'inline; filename="{doc.filename}"', "X-Content-SHA256": doc.sha256})


