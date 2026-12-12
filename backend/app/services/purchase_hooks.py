"""Connects purchase invoices to the CRM: financial-link check, timeline and payable balance."""
from datetime import UTC, datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import nlformat as fmt
from app.core.money import to_money
from app.models.purchases import PurchaseInvoice, PurchasePayment, PurchaseStatus
from app.routers import relations as rel_router
from app.schemas.crm import BalanceSummary, TimelineItem
from app.services import relations as rel_svc

OPEN = (PurchaseStatus.OPEN, PurchaseStatus.PARTIALLY_PAID)


def _has_purchases(db: Session, relation_id: int) -> bool:
    return db.scalar(select(PurchaseInvoice.id).where(PurchaseInvoice.relation_id == relation_id,
                                                      PurchaseInvoice.status != PurchaseStatus.CONCEPT).limit(1)) is not None


def _timeline(db: Session, relation_id: int) -> list[TimelineItem]:
    items = []
    for inv in db.scalars(select(PurchaseInvoice).where(PurchaseInvoice.relation_id == relation_id)):
        when = inv.booked_at or datetime.combine(inv.invoice_date, time(12), UTC)
        suffix = "" if inv.status != PurchaseStatus.CONCEPT else " (concept)"
        items.append(TimelineItem(type="purchase_invoice", id=inv.id, occurred_at=when,
                                  title=f"Inkoopfactuur {inv.supplier_invoice_number}{suffix}", amount=inv.total_gross,
                                  link=f"/inkoop/{inv.id}"))
    rows = db.execute(select(PurchasePayment, PurchaseInvoice.supplier_invoice_number)
                      .join(PurchaseInvoice, PurchaseInvoice.id == PurchasePayment.invoice_id)
                      .where(PurchaseInvoice.relation_id == relation_id)).all()
    for p, number in rows:
        items.append(TimelineItem(type="purchase_payment", id=p.id, occurred_at=datetime.combine(p.payment_date, time(12), UTC),
                                  title=f"Betaling {fmt.money(p.amount)} aan leverancier op {number}", amount=p.amount,
                                  link=f"/inkoop/{p.invoice_id}"))
    return items


def _balance(db: Session, relation_id: int, b: BalanceSummary) -> BalanceSummary:
    b.payable_open = to_money(db.scalar(select(func.coalesce(func.sum(PurchaseInvoice.total_gross - PurchaseInvoice.amount_paid), 0))
                                        .where(PurchaseInvoice.relation_id == relation_id, PurchaseInvoice.status.in_(OPEN))) or 0)
    return b


rel_svc.FINANCIAL_LINK_CHECKS.append(_has_purchases)
rel_router.TIMELINE_PROVIDERS.append(_timeline)
rel_router.BALANCE_PROVIDERS.append(_balance)
