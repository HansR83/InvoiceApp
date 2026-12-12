"""Connects sales invoices to the CRM: financial-link check, timeline and balance."""
from datetime import UTC, date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import nlformat as fmt
from app.core.money import to_money
from app.models.sales import InvoiceKind, InvoiceStatus, SalesInvoice, SalesPayment
from app.routers import relations as rel_router
from app.schemas.crm import BalanceSummary, TimelineItem
from app.services import relations as rel_svc

OPEN = (InvoiceStatus.FINAL, InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID)


def _has_invoices(db: Session, relation_id: int) -> bool:
    return db.scalar(select(SalesInvoice.id).where(SalesInvoice.relation_id == relation_id,
                                                   SalesInvoice.status != InvoiceStatus.CONCEPT).limit(1)) is not None


def _timeline(db: Session, relation_id: int) -> list[TimelineItem]:
    items = []
    for inv in db.scalars(select(SalesInvoice).where(SalesInvoice.relation_id == relation_id)):
        when = inv.finalized_at or datetime.combine(inv.invoice_date, time(12), UTC)
        label = "Creditfactuur" if inv.kind == InvoiceKind.CREDIT else "Factuur"
        items.append(TimelineItem(type="credit_invoice" if inv.kind == InvoiceKind.CREDIT else "invoice", id=inv.id,
                                  occurred_at=when, title=f"{label} {inv.number or '(concept)'}", amount=inv.total_gross,
                                  link=f"/facturen/{inv.id}"))
    rows = db.execute(select(SalesPayment, SalesInvoice.number).join(SalesInvoice, SalesInvoice.id == SalesPayment.invoice_id)
                      .where(SalesInvoice.relation_id == relation_id)).all()
    for p, number in rows:
        items.append(TimelineItem(type="payment", id=p.id, occurred_at=datetime.combine(p.payment_date, time(12), UTC),
                                  title=f"Betaling {fmt.money(p.amount)} op {number}", amount=p.amount,
                                  link=f"/facturen/{p.invoice_id}"))
    return items


def _balance(db: Session, relation_id: int, b: BalanceSummary) -> BalanceSummary:
    open_expr = SalesInvoice.total_gross - SalesInvoice.amount_paid - SalesInvoice.amount_credited
    base = select(func.coalesce(func.sum(open_expr), 0)).where(
        SalesInvoice.relation_id == relation_id, SalesInvoice.kind == InvoiceKind.INVOICE, SalesInvoice.status.in_(OPEN))
    b.receivable_open = to_money(db.scalar(base) or 0)
    b.receivable_overdue = to_money(db.scalar(base.where(SalesInvoice.due_date < date.today())) or 0)
    b.invoiced_this_year = to_money(db.scalar(select(func.coalesce(func.sum(SalesInvoice.total_net), 0)).where(
        SalesInvoice.relation_id == relation_id, SalesInvoice.status != InvoiceStatus.CONCEPT,
        func.extract("year", SalesInvoice.invoice_date) == date.today().year)) or 0)
    return b


rel_svc.FINANCIAL_LINK_CHECKS.append(_has_invoices)
rel_router.TIMELINE_PROVIDERS.append(_timeline)
rel_router.BALANCE_PROVIDERS.append(_balance)
