"""Journal entries for sales and purchase documents and their payments, plus a backfill for
invoices that were finalized before the booking engine existed (phase 3 data)."""
import logging
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.journal import Journal
from app.models.purchases import PurchaseInvoice, PurchasePayment
from app.models.sales import InvoiceKind, InvoiceStatus, PaymentMethod, SalesInvoice, SalesPayment
from app.models.vat import VatKind
from app.services import journal as jr
from app.services import purchases as purchase_svc
from app.services import sales as sales_svc
from app.services.company import get_company
from app.services.vat_rates import rate_on

log = logging.getLogger(__name__)

REVENUE_ROLE = {VatKind.ZERO: "revenue_zero", VatKind.EXEMPT: "revenue_exempt", VatKind.REVERSE_NL: "revenue_reverse",
                VatKind.ICP: "revenue_icp", VatKind.EXPORT: "revenue_export"}


def _standard_role(code: str, percentage: Decimal, high: str, low: str) -> str:
    if code == "HOOG":
        return high
    if code == "LAAG":
        return low
    return high if percentage >= 15 else low


def vat_payable_role(code: str, percentage: Decimal) -> str:
    if code in ("HOOG", "LAAG") or percentage > 0:
        return _standard_role(code, percentage, "vat_payable_high", "vat_payable_low")
    return "vat_payable_other"


def money_account(db: Session, method: PaymentMethod) -> int:
    return jr.account_id(db, "cash" if method == PaymentMethod.CASH else "bank")


# ---- Sales ---------------------------------------------------------------------------

def book_sales_invoice(db: Session, inv: SalesInvoice, user_id: int | None) -> None:
    if jr.has_entry(db, "sales_invoice", inv.id):
        return
    on = sales_svc.tax_date(inv)
    label = "Creditfactuur" if inv.kind == InvoiceKind.CREDIT else "Factuur"
    lines = [jr.Line(jr.account_id(db, "debtors"), inv.total_gross, f"{label} {inv.number}", relation_id=inv.relation_id)]
    for l in inv.lines:
        rate = rate_on(db, l.vat_code, on)
        if l.revenue_account_id:
            revenue = l.revenue_account_id
        elif rate.kind == VatKind.STANDARD:
            revenue = jr.account_id(db, _standard_role(rate.code, l.vat_percentage, "revenue_high", "revenue_low"))
        else:
            revenue = jr.account_id(db, REVENUE_ROLE[rate.kind])
        lines.append(jr.Line(revenue, -l.net_amount, f"{label} {inv.number}", vat_code=l.vat_code))
        if l.vat_amount:
            lines.append(jr.Line(jr.account_id(db, vat_payable_role(rate.code, l.vat_percentage)), -l.vat_amount,
                                 f"Btw {label.lower()} {inv.number}", vat_code=l.vat_code))
    jr.post(db, Journal.SALES, inv.invoice_date, f"{label} {inv.number}", lines, user_id,
            source_type="sales_invoice", source_id=inv.id, relation_id=inv.relation_id)


def book_sales_payment(db: Session, p: SalesPayment, inv: SalesInvoice, user_id: int | None) -> None:
    if jr.has_entry(db, "sales_payment", p.id):
        return
    text = f"{'Terugbetaling' if p.amount < 0 else 'Betaling'} factuur {inv.number}" + (f" ({p.reference})" if p.reference else "")
    journal = Journal.CASH if p.method == PaymentMethod.CASH else Journal.BANK
    jr.post(db, journal, p.payment_date, text,
            [jr.Line(money_account(db, p.method), p.amount, text),
             jr.Line(jr.account_id(db, "debtors"), -p.amount, text, relation_id=inv.relation_id)],
            user_id, source_type="sales_payment", source_id=p.id, relation_id=inv.relation_id)


# ---- Purchases -----------------------------------------------------------------------

def book_purchase_invoice(db: Session, inv: PurchaseInvoice, user_id: int | None) -> None:
    if jr.has_entry(db, "purchase_invoice", inv.id):
        return
    kor = get_company(db).kor_enabled
    text = f"Inkoopfactuur {inv.supplier_invoice_number}"
    lines = [jr.Line(jr.account_id(db, "creditors"), -inv.total_gross, text, relation_id=inv.relation_id)]
    vat_in = jr.account_id(db, "vat_receivable")
    for l in inv.lines:
        kind = purchase_svc.line_kind(db, inv, l)
        cost = l.net_amount
        if kind in purchase_svc.REVERSE_KINDS:
            # Self-assessed VAT: payable and (if deductible) receivable at the same time.
            lines.append(jr.Line(jr.account_id(db, "vat_payable_reverse"), -l.vat_amount, f"Btw verlegd {text}", vat_code=l.vat_code))
            if kor:
                cost += l.vat_amount
            else:
                lines.append(jr.Line(vat_in, l.vat_amount, f"Voorbelasting verlegd {text}", vat_code=l.vat_code))
        elif l.vat_amount:
            if kor:
                cost += l.vat_amount   # without a VAT number, input VAT is a cost
            else:
                lines.append(jr.Line(vat_in, l.vat_amount, f"Voorbelasting {text}", vat_code=l.vat_code))
        lines.append(jr.Line(l.account_id, cost, l.description or text, vat_code=l.vat_code))
    jr.post(db, Journal.PURCHASE, inv.invoice_date, f"{text}{' – ' + inv.description if inv.description else ''}", lines, user_id,
            source_type="purchase_invoice", source_id=inv.id, relation_id=inv.relation_id)


def book_purchase_payment(db: Session, p: PurchasePayment, inv: PurchaseInvoice, user_id: int | None) -> None:
    if jr.has_entry(db, "purchase_payment", p.id):
        return
    text = f"{'Terugontvangst' if p.amount < 0 else 'Betaling'} inkoopfactuur {inv.supplier_invoice_number}" + (
        f" ({p.reference})" if p.reference else "")
    journal = Journal.CASH if p.method == PaymentMethod.CASH else Journal.BANK
    jr.post(db, journal, p.payment_date, text,
            [jr.Line(jr.account_id(db, "creditors"), p.amount, text, relation_id=inv.relation_id),
             jr.Line(money_account(db, p.method), -p.amount, text)],
            user_id, source_type="purchase_payment", source_id=p.id, relation_id=inv.relation_id)


def backfill(db: Session) -> int:
    """Book finalized sales invoices and payments that have no journal entry yet (idempotent)."""
    count = 0
    invoices = db.scalars(select(SalesInvoice).where(SalesInvoice.status != InvoiceStatus.CONCEPT)
                          .order_by(SalesInvoice.finalized_at, SalesInvoice.id)).all()
    for inv in invoices:
        if not jr.has_entry(db, "sales_invoice", inv.id):
            book_sales_invoice(db, inv, None)
            count += 1
    for p in db.scalars(select(SalesPayment).order_by(SalesPayment.id)):
        if not jr.has_entry(db, "sales_payment", p.id):
            book_sales_payment(db, p, db.get(SalesInvoice, p.invoice_id), None)  # type: ignore[arg-type]
            count += 1
    return count


sales_svc.AFTER_FINALIZE.append(book_sales_invoice)
sales_svc.AFTER_PAYMENT.append(book_sales_payment)
purchase_svc.AFTER_BOOK.append(book_purchase_invoice)
purchase_svc.AFTER_PAYMENT.append(book_purchase_payment)

