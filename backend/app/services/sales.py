"""Sales invoices: calculation, legal checks, finalization, payments, credit notes."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import nlformat as fmt
from app.core.errors import AppError
from app.core.time import utcnow
from app.core.validators import is_eu, vat_country
from app.models.crm import CustomerType, Relation
from app.models.items import Item, StockMovement, StockMovementKind
from app.models.sales import (
    InvoiceKind, InvoiceStatus, InvoiceTemplate, SalesInvoice, SalesInvoiceLine, SalesPayment,
)
from app.models.settings import CompanySettings
from app.models.vat import VatKind
from app.services import audit, doc_i18n, documents
from app.services.company import get_company, missing_for_invoicing
from app.services.numbering import format_number, next_sequence
from app.services.relations import billing_address
from app.services.vat_engine import LineInput, calc_invoice
from app.services.vat_rates import rate_on, to_info

ZERO = Decimal("0.00")

# Hooks for later phases: period locks (book years) and journal entries.
BEFORE_FINALIZE_CHECKS: list = []   # fn(db, invoice) -> list[str] of problems
AFTER_FINALIZE: list = []           # fn(db, invoice, user_id)
AFTER_PAYMENT: list = []            # fn(db, payment, invoice, user_id)


def tax_date(inv: SalesInvoice) -> date:
    """The VAT rate is the one valid on the date of supply (if given), else the invoice date."""
    return inv.supply_date or inv.invoice_date


def payment_term(rel: Relation, company: CompanySettings) -> int:
    return rel.payment_term_days if rel.payment_term_days is not None else company.default_payment_term_days


def recalculate(db: Session, inv: SalesInvoice) -> None:
    """Recompute line and invoice totals from the VAT engine (concept invoices only)."""
    company = get_company(db)
    on = tax_date(inv)
    rates = {}
    for line in inv.lines:
        if line.vat_code not in rates:
            rates[line.vat_code] = rate_on(db, line.vat_code, on)
    totals = calc_invoice([LineInput(quantity=l.quantity, unit_price=l.unit_price, rate=to_info(rates[l.vat_code]),
                                     discount_percentage=l.discount_percentage) for l in inv.lines],
                          kor=company.kor_enabled)
    for line, res in zip(inv.lines, totals.lines, strict=True):
        line.net_amount, line.vat_amount = res.net, res.vat
        line.vat_percentage = Decimal(0) if company.kor_enabled else rates[line.vat_code].percentage
    inv.total_net, inv.total_vat, inv.total_gross = totals.net, totals.vat, totals.gross
    inv.kor_applied = company.kor_enabled
    inv.due_date = inv.invoice_date + timedelta(days=inv.payment_term_days)


# ---- Snapshot and document data ---------------------------------------------------

def build_snapshot(db: Session, inv: SalesInvoice) -> dict[str, Any]:
    company = get_company(db)
    rel = db.get(Relation, inv.relation_id)
    assert rel is not None
    addr = billing_address(rel)
    on = tax_date(inv)
    rates = {code: rate_on(db, code, on) for code in {l.vat_code for l in inv.lines}}
    skus = {i.id: i.sku for i in db.scalars(select(Item).where(Item.id.in_([l.item_id for l in inv.lines if l.item_id])))}
    per_rate: dict[str, dict[str, Any]] = {}
    texts: list[str] = []
    lang = doc_i18n.lang_of(rel.language)
    for l in inv.lines:
        r = rates[l.vat_code]
        pr = per_rate.setdefault(l.vat_code, {"code": r.code, "kind": r.kind.value, "percentage": str(l.vat_percentage),
                                              "rubriek": r.sales_rubriek, "net": ZERO, "vat": ZERO})
        pr["net"] += l.net_amount
        pr["vat"] += l.vat_amount
        # Legal VAT note in the customer's language (Dutch: the text configured on the rate).
        note = r.invoice_text if lang == "nl" else (doc_i18n.VAT_NOTES[lang].get(r.kind.value) if r.invoice_text else None)
        if note and note not in texts and not company.kor_enabled:
            texts.append(note)
    if company.kor_enabled and company.kor_text:
        texts.insert(0, company.kor_text if lang == "nl" else doc_i18n.KOR_NOTE[lang])
    credited = db.get(SalesInvoice, inv.credited_invoice_id) if inv.credited_invoice_id else None
    contact = rel.contacts[0].name if rel.contacts and rel.is_company else ""
    return {
        "seller": {k: getattr(company, k) for k in ("name", "street", "postal_code", "city", "country", "kvk_number",
                                                     "vat_number", "iban", "bic", "email", "phone", "website")},
        "buyer": {"id": rel.id, "code": rel.code or "", "name": rel.name, "contact": contact,
                  "street": addr.street if addr else "", "postal_code": addr.postal_code if addr else "",
                  "city": addr.city if addr else "", "country": (addr.country if addr else rel.country),
                  "customer_type": rel.customer_type.value, "is_company": rel.is_company},
        "language": lang,
        "lines": [{"sku": skus.get(l.item_id, "") if l.item_id else "", "description": l.description,
                   "quantity": str(l.quantity), "unit": l.unit, "unit_price": str(l.unit_price),
                   "discount": str(l.discount_percentage), "vat_code": l.vat_code, "vat_kind": rates[l.vat_code].kind.value,
                   "vat_percentage": str(l.vat_percentage), "net": str(l.net_amount), "vat": str(l.vat_amount)}
                  for l in inv.lines],
        "per_rate": [{**v, "net": str(v["net"]), "vat": str(v["vat"])} for v in per_rate.values()],
        "totals": {"net": str(inv.total_net), "vat": str(inv.total_vat), "gross": str(inv.total_gross)},
        "vat_texts": texts,
        "kor": company.kor_enabled,
        "terms": company.terms_and_conditions,
        "footer": "\n".join(x for x in (inv.footer_text or company.invoice_footer,) if x),
        "credited_number": credited.number if credited else None,
    }


def document_data(db: Session, inv: SalesInvoice) -> dict[str, Any]:
    snap = inv.snapshot or build_snapshot(db, inv)
    lang = doc_i18n.lang_of(snap.get("language"))  # snapshots from before languages existed are Dutch
    buyer = dict(snap["buyer"], country_name=documents.country_name(snap["buyer"]["country"], lang))
    lines = [{
        "sku": l["sku"], "description": l["description"], "quantity": fmt.number(l["quantity"]), "unit": l["unit"],
        "unit_price": fmt.money(l["unit_price"]), "discount": fmt.percentage(l["discount"]) if Decimal(l["discount"]) else "",
        "vat_label": "—" if snap["kor"] else documents.vat_label(l["vat_code"], l["vat_kind"], Decimal(l["vat_percentage"]), lang),
        "net": fmt.money(l["net"]),
    } for l in snap["lines"]]
    per_rate = [] if snap["kor"] else [{
        "label": documents.vat_label(r["code"], r["kind"], Decimal(r["percentage"]), lang),
        "net": fmt.money(r["net"]), "vat": fmt.money(r["vat"]),
    } for r in snap["per_rate"]]
    return {
        "seller": snap["seller"], "buyer": buyer, "language": lang, "lines": lines, "per_rate": per_rate,
        "show_discount": any(Decimal(l["discount"]) for l in snap["lines"]),
        "totals": {k: fmt.money(v) for k, v in snap["totals"].items()},
        "vat_texts": snap["vat_texts"], "terms": snap["terms"], "footer": snap["footer"],
        "credited_number": snap.get("credited_number"),
        "is_credit": inv.kind == InvoiceKind.CREDIT, "number": inv.number or "CONCEPT",
        "invoice_date": fmt.dmy(inv.invoice_date), "due_date": fmt.dmy(inv.due_date),
        "supply_date": fmt.dmy(inv.supply_date) if inv.supply_date and inv.supply_date != inv.invoice_date else "",
        "payment_term_days": inv.payment_term_days, "reference": inv.reference, "intro_text": inv.intro_text,
    }


def get_template(db: Session, template_id: int | None) -> InvoiceTemplate:
    tpl = db.get(InvoiceTemplate, template_id) if template_id else None
    if tpl is None:
        tpl = db.scalar(select(InvoiceTemplate).where(InvoiceTemplate.is_default.is_(True)))
    if tpl is None:
        tpl = db.scalar(select(InvoiceTemplate).order_by(InvoiceTemplate.id))
    if tpl is None:
        raise AppError(500, "no_template", "Er is geen factuursjabloon.")
    return tpl


def render_pdf(db: Session, inv: SalesInvoice) -> bytes:
    company = get_company(db)
    tpl = get_template(db, inv.template_id)
    data = document_data(db, inv)
    data["logo_data_uri"] = documents.logo_data_uri(company.logo_path, company.logo_mime) if tpl.show_logo else None
    if tpl.footer_text:
        data["footer"] = "\n".join(x for x in (data["footer"], tpl.footer_text) if x)
    return documents.html_to_pdf(documents.render_invoice_html(data, tpl, draft=not inv.is_final))


# ---- Legal checks ----------------------------------------------------------------

def finalize_problems(db: Session, inv: SalesInvoice) -> list[str]:
    """Everything art. 35a Wet OB (and the KvK rules) require, in plain Dutch."""
    problems: list[str] = []
    company = get_company(db)
    missing = missing_for_invoicing(company)
    if company.kor_enabled and "Btw-identificatienummer" in missing:
        missing.remove("Btw-identificatienummer")
    if missing:
        problems.append("Vul bij Instellingen → Bedrijf nog in: " + ", ".join(missing) + ".")
    rel = db.get(Relation, inv.relation_id)
    if rel is None:
        return problems + ["Kies een klant."]
    addr = billing_address(rel)
    if not rel.name or rel.anonymized_at:
        problems.append("De klant heeft geen (geldige) naam.")
    if not addr or not (addr.street and addr.city):
        problems.append(f"Vul het factuuradres van {rel.name} in (straat en plaats).")
    if not inv.lines:
        problems.append("Voeg minimaal één factuurregel toe.")
    on = tax_date(inv)
    for i, l in enumerate(inv.lines, start=1):
        if not l.description.strip():
            problems.append(f"Regel {i}: vul een omschrijving in.")
        if l.quantity == 0:
            problems.append(f"Regel {i}: het aantal mag niet 0 zijn.")
        try:
            r = rate_on(db, l.vat_code, on)
        except AppError as e:
            problems.append(f"Regel {i}: {e.detail['message']}")
            continue
        if r.kind == VatKind.ICP:
            country = vat_country(rel.vat_number) if rel.vat_number else rel.country
            if rel.country == "NL" or not is_eu(rel.country) or (country and country == "NL"):
                problems.append(f"Regel {i}: een intracommunautaire levering kan alleen aan een bedrijf in een ander EU-land.")
            if rel.customer_type == CustomerType.PRIVATE:
                problems.append(f"Regel {i}: ICP is niet mogelijk voor een particulier.")
        if r.kind == VatKind.EXPORT and is_eu(rel.country):
            problems.append(f"Regel {i}: het exporttarief geldt alleen voor klanten buiten de EU.")
        if r.kind == VatKind.REVERSE_NL and rel.country != "NL":
            problems.append(f"Regel {i}: binnenlandse verlegging geldt alleen voor Nederlandse klanten.")
    if inv.invoice_date > date.today():
        problems.append("De factuurdatum ligt in de toekomst.")
    if inv.kind == InvoiceKind.INVOICE and inv.total_gross < 0:
        problems.append("Het totaal is negatief. Gebruik een creditfactuur voor correcties.")
    if inv.kind == InvoiceKind.CREDIT:
        orig = db.get(SalesInvoice, inv.credited_invoice_id) if inv.credited_invoice_id else None
        if not orig or not orig.is_final:
            problems.append("Een creditfactuur moet verwijzen naar een definitieve factuur.")
        elif inv.total_gross > 0:
            problems.append("Het totaal van een creditfactuur moet negatief zijn.")
        elif -inv.total_gross > orig.total_gross - orig.amount_credited:
            problems.append(f"U crediteert meer dan er nog op factuur {orig.number} openstaat "
                            f"({fmt.money(orig.total_gross - orig.amount_credited)}).")
    for check in BEFORE_FINALIZE_CHECKS:
        problems.extend(check(db, inv))
    from app.services.periods import lock_problem  # late import: periods depends on the journal engine
    locked = lock_problem(db, inv.invoice_date, touches_vat=True, create=False)
    if locked:
        problems.append(locked)
    return problems


# ---- Finalize --------------------------------------------------------------------

def finalize(db: Session, inv: SalesInvoice, user_id: int, ip: str | None) -> SalesInvoice:
    if inv.is_final:
        raise AppError(409, "already_final", "Deze factuur is al definitief.")
    recalculate(db, inv)
    db.flush()
    problems = finalize_problems(db, inv)
    if problems:
        raise AppError(422, "finalize_blocked", "De factuur kan nog niet definitief worden gemaakt.",
                       extra={"problems": problems})
    company = get_company(db)
    scope = "credit" if inv.kind == InvoiceKind.CREDIT else "invoice"
    fmt_str = company.credit_number_format if inv.kind == InvoiceKind.CREDIT else company.invoice_number_format
    year = inv.invoice_date.year
    seq = next_sequence(db, scope, year)
    number = format_number(fmt_str, year, seq)
    if db.scalar(select(SalesInvoice.id).where(SalesInvoice.number == number)):
        raise AppError(409, "number_clash", f"Factuurnummer {number} bestaat al. Controleer het nummerformaat.")
    snapshot = build_snapshot(db, inv)
    # Line-level stock movements (before the invoice becomes immutable).
    for l in inv.lines:
        if l.item_id:
            item = db.get(Item, l.item_id)
            if item and item.track_stock:
                qty = -l.quantity  # an invoice takes stock out; a credit (negative qty) puts it back
                kind = StockMovementKind.SALE_CREDIT if inv.kind == InvoiceKind.CREDIT else StockMovementKind.SALE
                db.add(StockMovement(item_id=item.id, movement_date=inv.invoice_date, quantity=qty, kind=kind,
                                     source_type="sales_invoice", source_id=inv.id, user_id=user_id,
                                     reason=f"{'Creditfactuur' if inv.kind == InvoiceKind.CREDIT else 'Factuur'} {number}"))
                item.stock_quantity += qty
    before = audit.snapshot(inv)
    inv.number, inv.sequence_year, inv.sequence_value = number, year, seq
    inv.snapshot = snapshot
    inv.finalized_at = utcnow()
    inv.finalized_by = user_id
    inv.status = InvoiceStatus.FINAL
    db.flush()
    # Store the exact PDF of the finalized document.
    pdf = render_pdf(db, inv)
    doc = documents.store(db, "sales_invoice", f"{'creditfactuur' if inv.kind == InvoiceKind.CREDIT else 'factuur'}-{number}.pdf",
                          pdf, "application/pdf", user_id)
    inv.pdf_document_id = doc.id
    if inv.kind == InvoiceKind.CREDIT:
        apply_credit(db, inv)
    db.flush()
    old, new = audit.diff(before, audit.snapshot(inv))
    audit.record(db, user_id=user_id, action="finalize", entity_type="sales_invoice", entity_id=inv.id,
                 old=old, new={**new, "lines": snapshot["lines"]}, ip=ip, note=f"Nummer {number}")
    for hook in AFTER_FINALIZE:
        hook(db, inv, user_id)
    return inv


def refresh_status(inv: SalesInvoice) -> None:
    if not inv.is_final:
        return
    if inv.kind == InvoiceKind.CREDIT:
        inv.status = InvoiceStatus.PAID if inv.open_amount == 0 else (InvoiceStatus.SENT if inv.sent_at else InvoiceStatus.FINAL)
        return
    if inv.total_gross > 0 and inv.amount_credited >= inv.total_gross:
        # Fully credited stays "Gecrediteerd", also when money was received: any refund shows as a negative open amount.
        inv.status = InvoiceStatus.CREDITED
    elif inv.open_amount <= 0:
        inv.status = InvoiceStatus.PAID
    elif inv.amount_paid != 0 or inv.amount_credited != 0:
        inv.status = InvoiceStatus.PARTIALLY_PAID
    else:
        inv.status = InvoiceStatus.SENT if inv.sent_at else InvoiceStatus.FINAL


def apply_credit(db: Session, credit: SalesInvoice) -> None:
    """A finalized credit note is settled against the original invoice."""
    orig = db.get(SalesInvoice, credit.credited_invoice_id)
    assert orig is not None
    orig.amount_credited += -credit.total_gross
    credit.amount_paid = credit.total_gross  # fully settled against the original
    refresh_status(orig)
    refresh_status(credit)


def credit_total(db: Session, invoice_id: int) -> Decimal:
    return db.scalar(select(func.coalesce(func.sum(SalesInvoice.total_gross), 0)).where(
        SalesInvoice.credited_invoice_id == invoice_id, SalesInvoice.status != InvoiceStatus.CONCEPT)) or ZERO


def create_credit(db: Session, orig: SalesInvoice, user_id: int) -> SalesInvoice:
    if not orig.is_final or orig.kind != InvoiceKind.INVOICE:
        raise AppError(409, "not_creditable", "Alleen een definitieve factuur kan worden gecrediteerd.")
    if orig.amount_credited >= orig.total_gross:
        raise AppError(409, "fully_credited", "Deze factuur is al volledig gecrediteerd.")
    credit = SalesInvoice(kind=InvoiceKind.CREDIT, status=InvoiceStatus.CONCEPT, relation_id=orig.relation_id,
                          invoice_date=date.today(), supply_date=orig.supply_date or orig.invoice_date,
                          payment_term_days=0, due_date=date.today(), reference=orig.reference,
                          intro_text="", footer_text=orig.footer_text, template_id=orig.template_id,
                          credited_invoice_id=orig.id, created_by=user_id)
    credit.lines = [SalesInvoiceLine(position=l.position, item_id=l.item_id, description=l.description,
                                     quantity=-l.quantity, unit=l.unit, unit_price=l.unit_price,
                                     discount_percentage=l.discount_percentage, vat_code=l.vat_code,
                                     revenue_account_id=l.revenue_account_id) for l in orig.lines]
    db.add(credit)
    db.flush()
    recalculate(db, credit)
    return credit


# ---- Payments --------------------------------------------------------------------

def register_payment(db: Session, inv: SalesInvoice, payment: SalesPayment, user_id: int) -> SalesPayment:
    if not inv.is_final:
        raise AppError(409, "not_final", "Betalingen kunnen alleen op definitieve facturen worden geregistreerd.")
    if payment.amount == 0:
        raise AppError(422, "zero_amount", "Het bedrag mag niet 0 zijn.")
    if payment.payment_date > date.today():
        raise AppError(422, "future_payment", "De betaaldatum ligt in de toekomst.")
    open_amount = inv.open_amount
    if payment.amount > 0 and payment.amount > open_amount:
        raise AppError(422, "overpayment", f"Het bedrag is hoger dan het openstaande bedrag ({fmt.money(open_amount)}).")
    if payment.amount < 0 and payment.reverses_payment_id is None and -payment.amount > -min(open_amount, ZERO):
        raise AppError(422, "bad_refund", "Een terugbetaling kan niet hoger zijn dan het te veel ontvangen bedrag.")
    payment.invoice_id = inv.id
    payment.created_by = user_id
    db.add(payment)
    inv.amount_paid += payment.amount
    refresh_status(inv)
    db.flush()
    for hook in AFTER_PAYMENT:
        hook(db, payment, inv, user_id)
    return payment


def overdue_invoices(db: Session, on: date | None = None) -> list[SalesInvoice]:
    on = on or date.today()
    return list(db.scalars(select(SalesInvoice).where(
        SalesInvoice.kind == InvoiceKind.INVOICE,
        SalesInvoice.status.in_([InvoiceStatus.FINAL, InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID]),
        SalesInvoice.due_date < on).order_by(SalesInvoice.due_date)))
