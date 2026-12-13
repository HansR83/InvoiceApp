"""VAT return overview (btw-aangifte) and ICP overview (opgaaf intracommunautaire prestaties).

Figures come from the documents (sales and purchase invoices, by invoice date) plus memorial
entries on VAT accounts, so every number can be traced back. Nothing is submitted: the overview
is for filing by hand. The structure (rubriek codes, amounts per rubriek) is what an SBR/Digipoort
submission would need later.
"""
from datetime import date
from decimal import ROUND_DOWN, ROUND_UP, Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.money import ZERO
from app.models.crm import Relation
from app.models.journal import Journal, JournalEntry, JournalLine
from app.models.ledger import LedgerAccount
from app.models.purchases import PurchaseInvoice, PurchaseStatus
from app.models.sales import InvoiceStatus, SalesInvoice
from app.models.vat import VatKind
from app.services import sales as sales_svc
from app.services.vat_rates import rate_on

REVERSE = (VatKind.REVERSE_NL, VatKind.ICP, VatKind.EXPORT)

# The Belastingdienst form, in order. has_vat: the rubriek has a VAT column.
RUBRIEKEN: list[tuple[str, str, str, bool]] = [
    ("1", "1a", "Leveringen/diensten belast met hoog tarief", True),
    ("1", "1b", "Leveringen/diensten belast met laag tarief", True),
    ("1", "1c", "Leveringen/diensten belast met overige tarieven, behalve 0%", True),
    ("1", "1d", "Privégebruik", True),
    ("1", "1e", "Leveringen/diensten belast met 0% of niet bij u belast", False),
    ("2", "2a", "Leveringen/diensten waarbij de omzetbelasting naar u is verlegd", True),
    ("3", "3a", "Leveringen naar landen buiten de EU (uitvoer)", False),
    ("3", "3b", "Leveringen naar of diensten in landen binnen de EU", False),
    ("3", "3c", "Installatie/afstandsverkopen binnen de EU", False),
    ("4", "4a", "Leveringen/diensten uit landen buiten de EU", True),
    ("4", "4b", "Leveringen/diensten uit landen binnen de EU", True),
]
SECTIONS = {"1": "Prestaties binnenland", "2": "Verleggingsregelingen binnenland", "3": "Prestaties naar of in het buitenland",
            "4": "Prestaties vanuit het buitenland aan u verricht", "5": "Voorbelasting, schattingen en eindtotaal"}
PAYABLE_ROLES = ("vat_payable_high", "vat_payable_low", "vat_payable_reverse", "vat_payable_other")


def whole_down(v: Decimal) -> Decimal:
    return v.quantize(Decimal("1"), rounding=ROUND_DOWN)


def whole_up(v: Decimal) -> Decimal:
    return v.quantize(Decimal("1"), rounding=ROUND_UP)


def _item(kind: str, id_: int, number: str, rel: str, d: date, net: Decimal, vat: Decimal, link: str | None) -> dict[str, Any]:
    return {"kind": kind, "id": id_, "number": number, "relation_name": rel, "date": d, "net": net, "vat": vat, "link": link}


def vat_return(db: Session, start: date, end: date) -> dict[str, Any]:
    box: dict[str, dict[str, Any]] = {c: {"net": ZERO, "vat": ZERO, "items": {}} for _, c, _, _ in RUBRIEKEN}
    box["5b"] = {"net": ZERO, "vat": ZERO, "items": {}}
    box["corr_5a"] = {"net": ZERO, "vat": ZERO, "items": {}}
    names = dict(db.execute(select(Relation.id, Relation.name)).all())
    not_in_return: list[dict[str, Any]] = []
    kor_invoices = 0

    def add(code: str, key: tuple, item: dict[str, Any], net: Decimal, vat: Decimal) -> None:
        b = box[code]
        b["net"] += net
        b["vat"] += vat
        it = b["items"].setdefault(key, {**item, "net": ZERO, "vat": ZERO})
        it["net"] += net
        it["vat"] += vat

    # Sales: by invoice date (factuurstelsel)
    for inv in db.scalars(select(SalesInvoice).where(SalesInvoice.status != InvoiceStatus.CONCEPT,
                                                     SalesInvoice.invoice_date >= start, SalesInvoice.invoice_date <= end)):
        if inv.kor_applied:
            kor_invoices += 1
            continue
        base = _item("sales_invoice", inv.id, inv.number or "", names.get(inv.relation_id, ""), inv.invoice_date, ZERO, ZERO,
                     f"/facturen/{inv.id}")
        for l in inv.lines:
            rate = rate_on(db, l.vat_code, sales_svc.tax_date(inv))
            if not rate.sales_rubriek:
                not_in_return.append({**base, "net": l.net_amount, "vat": ZERO, "reason": rate.description})
                continue
            add(rate.sales_rubriek, ("s", inv.id), base, l.net_amount, l.vat_amount)

    # Purchases: reverse-charge lines go to 2a/4a/4b; deductible VAT (as booked) to 5b
    vat_in = db.scalar(select(LedgerAccount.id).where(LedgerAccount.system_role == "vat_receivable"))
    for inv in db.scalars(select(PurchaseInvoice).where(PurchaseInvoice.status != PurchaseStatus.CONCEPT,
                                                        PurchaseInvoice.invoice_date >= start, PurchaseInvoice.invoice_date <= end)):
        base = _item("purchase_invoice", inv.id, inv.supplier_invoice_number, names.get(inv.relation_id, ""), inv.invoice_date,
                     ZERO, ZERO, f"/inkoop/{inv.id}")
        for l in inv.lines:
            rate = rate_on(db, l.vat_code, inv.invoice_date)
            if rate.kind in REVERSE and rate.purchase_rubriek:
                add(rate.purchase_rubriek, ("p", inv.id), base, l.net_amount, l.vat_amount)
        deductible = [Decimal(v) for v in db.scalars(
            select(JournalLine.debit - JournalLine.credit).join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
            .where(JournalEntry.source_type == "purchase_invoice", JournalEntry.source_id == inv.id,
                   JournalEntry.reverses_entry_id.is_(None), JournalLine.account_id == vat_in))]
        if deductible:
            add("5b", ("p", inv.id), base, sum((l.net_amount for l in inv.lines), ZERO), sum(deductible, ZERO))

    # Manual corrections: memorial entries on VAT accounts (not the settlement of a filed return)
    roles = dict(db.execute(select(LedgerAccount.id, LedgerAccount.system_role)
                            .where(LedgerAccount.system_role.in_(("vat_receivable",) + PAYABLE_ROLES))).all())
    rows = db.execute(select(JournalLine, JournalEntry).join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                      .where(JournalLine.account_id.in_(list(roles)), JournalEntry.journal == Journal.MEMORIAL,
                             JournalEntry.entry_date >= start, JournalEntry.entry_date <= end,
                             or_(JournalEntry.source_type.is_(None), JournalEntry.source_type != "vat_period"))).all()
    for line, entry in rows:
        item = _item("journal_entry", entry.id, entry.number, "", entry.entry_date, ZERO, ZERO, f"/journaal?post={entry.id}")
        if roles[line.account_id] == "vat_receivable":
            add("5b", ("j", entry.id), item, ZERO, line.debit - line.credit)
        else:
            add("corr_5a", ("j", entry.id), item, ZERO, line.credit - line.debit)

    rubrieken = []
    total_5a = ZERO
    total_5a_rounded = ZERO
    for section, code, label, has_vat in RUBRIEKEN:
        b = box[code]
        vat = b["vat"] if has_vat else ZERO
        total_5a += vat
        total_5a_rounded += whole_down(vat)
        rubrieken.append({"section": section, "code": code, "label": label, "has_vat": has_vat,
                          "net": b["net"], "vat": vat if has_vat else None,
                          "net_rounded": whole_down(b["net"]), "vat_rounded": whole_down(vat) if has_vat else None,
                          "items": sorted(b["items"].values(), key=lambda i: (i["date"], i["number"]))})
    corr = box["corr_5a"]["vat"]
    a5 = total_5a + corr
    a5_rounded = total_5a_rounded + whole_down(corr)
    b5 = box["5b"]["vat"]
    b5_rounded = whole_up(b5)
    # What the ledger says, to catch differences (for example VAT booked straight on a VAT account)
    ledger_rows = db.execute(select(LedgerAccount.system_role, JournalLine.debit, JournalLine.credit)
                             .join(JournalLine, JournalLine.account_id == LedgerAccount.id)
                             .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                             .where(LedgerAccount.system_role.in_(("vat_receivable",) + PAYABLE_ROLES),
                                    JournalEntry.entry_date >= start, JournalEntry.entry_date <= end,
                                    or_(JournalEntry.source_type.is_(None), JournalEntry.source_type != "vat_period"))).all()
    ledger_5a = sum((c - d for r, d, c in ledger_rows if r != "vat_receivable"), ZERO)
    ledger_5b = sum((d - c for r, d, c in ledger_rows if r == "vat_receivable"), ZERO)
    return {
        "date_from": start, "date_to": end, "sections": SECTIONS, "rubrieken": rubrieken,
        "corrections_5a": {"vat": corr, "items": sorted(box["corr_5a"]["items"].values(), key=lambda i: i["date"])},
        "5a": a5, "5a_rounded": a5_rounded,
        "5b": b5, "5b_rounded": b5_rounded, "5b_items": sorted(box["5b"]["items"].values(), key=lambda i: (i["date"], i["number"])),
        "5c": a5 - b5, "5c_rounded": a5_rounded - b5_rounded,
        "total": a5 - b5, "total_rounded": a5_rounded - b5_rounded,
        "ledger": {"5a": ledger_5a, "5b": ledger_5b, "matches": ledger_5a == a5 and ledger_5b == b5},
        "not_in_return": not_in_return, "kor_invoices": kor_invoices,
    }


def icp_overview(db: Session, start: date, end: date) -> dict[str, Any]:
    """Intra-EU supplies (rubriek 3b) per customer VAT number, for the ICP declaration."""
    per: dict[tuple[str, str], dict[str, Any]] = {}
    rels = {r.id: r for r in db.scalars(select(Relation))}
    total = ZERO
    for inv in db.scalars(select(SalesInvoice).where(SalesInvoice.status != InvoiceStatus.CONCEPT,
                                                     SalesInvoice.invoice_date >= start, SalesInvoice.invoice_date <= end)
                          .order_by(SalesInvoice.invoice_date)):
        amount = ZERO
        for l in inv.lines:
            if rate_on(db, l.vat_code, sales_svc.tax_date(inv)).kind == VatKind.ICP:
                amount += l.net_amount
        if amount == 0:
            continue
        rel = rels.get(inv.relation_id)
        vat_id = (rel.vat_number if rel else "").replace(" ", "").upper()
        country = vat_id[:2] if vat_id[:2].isalpha() else (rel.country if rel else "")
        key = (country, vat_id)
        row = per.setdefault(key, {"country": country, "vat_number": vat_id, "relation_name": rel.name if rel else "",
                                   "relation_id": inv.relation_id, "amount": ZERO, "invoices": []})
        row["amount"] += amount
        row["invoices"].append({"id": inv.id, "number": inv.number, "date": inv.invoice_date, "amount": amount})
        total += amount
    rows = sorted(per.values(), key=lambda r: (r["country"], r["vat_number"]))
    for r in rows:
        r["amount_rounded"] = whole_down(r["amount"])
        r["missing_vat_number"] = not r["vat_number"]
    return {"date_from": start, "date_to": end, "rows": rows, "total": total}


def totals_per_period(db: Session, periods: list) -> list[dict[str, Any]]:
    out = []
    for p in periods:
        r = vat_return(db, p.start_date, p.end_date)
        out.append({"id": p.id, "label": p.label, "start_date": p.start_date, "end_date": p.end_date, "status": p.status.value,
                    "5a": r["5a"], "5b": r["5b"], "total": r["total"]})
    return out

