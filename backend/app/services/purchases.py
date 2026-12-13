"""Purchase invoices (inkoopfacturen): VAT calculation incl. reverse charge, booking, payments.

VAT kinds on the purchase side:
- standard / zero: the supplier charged VAT; it is deductible input VAT (rubriek 5b).
- reverse_nl (VERLEGD_NL, rubriek 2a), icp (EU supplier, rubriek 4b), export (import from outside the
  EU, rubriek 4a): the supplier charged no VAT. We self-assess it at the normal rate (reverse_rate_code,
  default HOOG) and book it both as payable and as deductible VAT.
- exempt: no VAT.
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.money import ZERO, to_money
from app.core.time import utcnow
from app.models.crm import Relation
from app.models.items import Item, StockMovement, StockMovementKind
from app.models.ledger import AccountType, LedgerAccount
from app.models.purchases import PurchaseInvoice, PurchaseInvoiceLine, PurchasePayment, PurchaseStatus
from app.models.vat import VatKind
from app.services.vat_rates import rate_on

REVERSE_KINDS = {VatKind.REVERSE_NL, VatKind.ICP, VatKind.EXPORT}

AFTER_BOOK: list = []     # fn(db, invoice, user_id)  -> journal entry (journal_hooks)
AFTER_PAYMENT: list = []  # fn(db, payment, invoice, user_id)


def line_kind(db: Session, inv: PurchaseInvoice, line: PurchaseInvoiceLine) -> VatKind:
    return rate_on(db, line.vat_code, inv.invoice_date).kind


def recalculate(db: Session, inv: PurchaseInvoice) -> None:
    net = vat = reverse = ZERO
    for l in inv.lines:
        rate = rate_on(db, l.vat_code, inv.invoice_date)
        if rate.kind in REVERSE_KINDS:
            base = rate_on(db, l.reverse_rate_code or "HOOG", inv.invoice_date)
            l.reverse_rate_code = base.code
            l.vat_percentage = base.percentage
        else:
            l.reverse_rate_code = None
            l.vat_percentage = rate.percentage
        if not l.vat_override:
            l.vat_amount = to_money(l.net_amount * l.vat_percentage / Decimal(100))
        if rate.kind == VatKind.EXEMPT:
            l.vat_amount = ZERO
        net += l.net_amount
        if rate.kind in REVERSE_KINDS:
            reverse += l.vat_amount
        else:
            vat += l.vat_amount
    inv.total_net, inv.total_vat, inv.total_reverse_vat = net, vat, reverse
    inv.total_gross = net + vat


def book_problems(db: Session, inv: PurchaseInvoice) -> list[str]:
    problems = []
    rel = db.get(Relation, inv.relation_id)
    if not rel or not rel.is_supplier:
        problems.append("Kies een leverancier.")
    if not inv.supplier_invoice_number.strip():
        problems.append("Vul het factuurnummer van de leverancier in.")
    if not inv.lines:
        problems.append("Voeg minimaal één regel toe.")
    if inv.invoice_date > date.today():
        problems.append("De factuurdatum ligt in de toekomst.")
    if inv.due_date < inv.invoice_date:
        problems.append("De vervaldatum ligt vóór de factuurdatum.")
    for i, l in enumerate(inv.lines, start=1):
        acc = db.get(LedgerAccount, l.account_id)
        if not acc or not acc.is_active:
            problems.append(f"Regel {i}: kies een actieve grootboekrekening.")
        elif acc.system_role in ("debtors", "creditors", "vat_receivable", "vat_payable_high", "vat_payable_low",
                                 "vat_payable_reverse", "vat_payable_other", "bank", "cash"):
            problems.append(f"Regel {i}: rekening {acc.code} {acc.name} kan niet op een inkoopregel worden gebruikt.")
        elif acc.account_type == AccountType.REVENUE:
            problems.append(f"Regel {i}: kies een kosten- of balansrekening, geen omzetrekening.")
        if l.net_amount == 0:
            problems.append(f"Regel {i}: het bedrag mag niet 0 zijn.")
        try:
            rate = rate_on(db, l.vat_code, inv.invoice_date)
        except AppError as e:
            problems.append(f"Regel {i}: {e.detail['message']}")
            continue
        if l.vat_override and rate.kind not in REVERSE_KINDS and rate.kind != VatKind.EXEMPT:
            expected = to_money(l.net_amount * rate.percentage / Decimal(100))
            if abs(l.vat_amount - expected) > Decimal("0.05") * max(1, len(inv.lines)):
                problems.append(f"Regel {i}: het btw-bedrag wijkt meer dan een paar cent af van {rate.percentage}% "
                                f"({expected}). Controleer de btw-code.")
        if l.item_id and l.quantity is None:
            problems.append(f"Regel {i}: vul het aantal in voor het voorraadartikel.")
    from app.services.periods import lock_problem  # late import: periods depends on the journal engine
    locked = lock_problem(db, inv.invoice_date, touches_vat=True, create=False)
    if locked:
        problems.append(locked)
    return problems


def book(db: Session, inv: PurchaseInvoice, user_id: int) -> PurchaseInvoice:
    if inv.is_booked:
        raise AppError(409, "already_booked", "Deze inkoopfactuur is al geboekt.")
    recalculate(db, inv)
    db.flush()
    problems = book_problems(db, inv)
    if problems:
        raise AppError(422, "book_blocked", "De inkoopfactuur kan nog niet worden geboekt.", extra={"problems": problems})
    for l in inv.lines:
        if l.item_id and l.quantity:
            item = db.get(Item, l.item_id)
            if item and item.track_stock:
                db.add(StockMovement(item_id=item.id, movement_date=inv.invoice_date, quantity=l.quantity,
                                     kind=StockMovementKind.PURCHASE, source_type="purchase_invoice", source_id=inv.id,
                                     user_id=user_id, reason=f"Inkoopfactuur {inv.supplier_invoice_number}"))
                item.stock_quantity += l.quantity
    inv.status = PurchaseStatus.OPEN
    inv.booked_at = utcnow()
    db.flush()
    for hook in AFTER_BOOK:
        hook(db, inv, user_id)
    refresh_status(inv)
    return inv


def refresh_status(inv: PurchaseInvoice) -> None:
    if not inv.is_booked:
        return
    if inv.total_gross != 0 and inv.open_amount == 0:
        inv.status = PurchaseStatus.PAID
    elif inv.amount_paid != 0:
        inv.status = PurchaseStatus.PARTIALLY_PAID
    else:
        inv.status = PurchaseStatus.PAID if inv.total_gross == 0 else PurchaseStatus.OPEN


def register_payment(db: Session, inv: PurchaseInvoice, payment: PurchasePayment, user_id: int) -> PurchasePayment:
    if not inv.is_booked:
        raise AppError(409, "not_booked", "Boek de inkoopfactuur eerst.")
    if payment.amount == 0:
        raise AppError(422, "zero_amount", "Het bedrag mag niet 0 zijn.")
    if payment.payment_date > date.today():
        raise AppError(422, "future_payment", "De betaaldatum ligt in de toekomst.")
    if payment.reverses_payment_id is None:
        # Same sign as the invoice (a supplier credit note is negative) and never more than is open.
        open_amount = inv.open_amount
        if (open_amount >= 0 and not ZERO < payment.amount <= open_amount) or (open_amount < 0 and not open_amount <= payment.amount < ZERO):
            raise AppError(422, "overpayment", f"Het bedrag moet tussen 0 en het openstaande bedrag ({open_amount}) liggen.")
    payment.invoice_id = inv.id
    payment.created_by = user_id
    db.add(payment)
    inv.amount_paid += payment.amount
    refresh_status(inv)
    db.flush()
    for hook in AFTER_PAYMENT:
        hook(db, payment, inv, user_id)
    return payment


def open_payables(db: Session) -> list[PurchaseInvoice]:
    return list(db.scalars(select(PurchaseInvoice).where(
        PurchaseInvoice.status.in_([PurchaseStatus.OPEN, PurchaseStatus.PARTIALLY_PAID])).order_by(PurchaseInvoice.due_date)))
