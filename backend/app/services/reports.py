"""Ledger reports computed from the journal: trial balance, ledger card, balance sheet,
profit and loss, aging, and dashboard figures.

Until book years can be closed (phase 5), profit-and-loss accounts are reset per calendar
year in the reports, and the results of earlier years are shown separately in equity.
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.money import ZERO
from app.models.crm import Relation
from app.models.journal import JournalEntry, JournalLine
from app.models.ledger import AccountType, LedgerAccount
from app.models.purchases import PurchaseInvoice, PurchasePayment, PurchaseStatus
from app.models.sales import InvoiceKind, InvoiceStatus, SalesInvoice, SalesPayment

BALANCE_TYPES = (AccountType.ASSET, AccountType.LIABILITY, AccountType.EQUITY)
PL_TYPES = (AccountType.REVENUE, AccountType.EXPENSE)


def natural(account_type: AccountType, debit: Decimal, credit: Decimal) -> Decimal:
    """Balance in the account's natural direction: assets/costs debit-positive, the rest credit-positive."""
    return debit - credit if account_type in (AccountType.ASSET, AccountType.EXPENSE) else credit - debit


def _sums(db: Session, date_from: date | None, date_to: date | None) -> dict[int, tuple[Decimal, Decimal]]:
    cond = []
    if date_from:
        cond.append(JournalEntry.entry_date >= date_from)
    if date_to:
        cond.append(JournalEntry.entry_date <= date_to)
    rows = db.execute(select(JournalLine.account_id, func.coalesce(func.sum(JournalLine.debit), 0),
                             func.coalesce(func.sum(JournalLine.credit), 0))
                      .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                      .where(*cond).group_by(JournalLine.account_id)).all()
    return {a: (Decimal(d), Decimal(c)) for a, d, c in rows}


def _accounts(db: Session) -> list[LedgerAccount]:
    return list(db.scalars(select(LedgerAccount).order_by(LedgerAccount.code)))


def opening_from(account: LedgerAccount, date_from: date) -> date | None:
    """Where the opening balance of a period starts counting: all history for balance-sheet
    accounts, the start of the calendar year for profit-and-loss accounts."""
    return None if account.account_type in BALANCE_TYPES else date(date_from.year, 1, 1)


def trial_balance(db: Session, date_from: date, date_to: date) -> dict[str, Any]:
    period = _sums(db, date_from, date_to)
    before_all = _sums(db, None, date_from - timedelta(days=1))
    before_year = _sums(db, date(date_from.year, 1, 1), date_from - timedelta(days=1))
    rows = []
    tot = {"opening_debit": ZERO, "opening_credit": ZERO, "debit": ZERO, "credit": ZERO, "closing_debit": ZERO, "closing_credit": ZERO}
    for acc in _accounts(db):
        od, oc = (before_all if acc.account_type in BALANCE_TYPES else before_year).get(acc.id, (ZERO, ZERO))
        d, c = period.get(acc.id, (ZERO, ZERO))
        if not any((od, oc, d, c)):
            continue
        opening = od - oc
        closing = opening + d - c
        row = {"account_id": acc.id, "code": acc.code, "name": acc.name, "account_type": acc.account_type.value,
               "category": acc.category,
               "opening_debit": max(opening, ZERO), "opening_credit": max(-opening, ZERO), "debit": d, "credit": c,
               "closing_debit": max(closing, ZERO), "closing_credit": max(-closing, ZERO)}
        for k in tot:
            tot[k] += row[k]
        rows.append(row)
    return {"date_from": date_from, "date_to": date_to, "rows": rows, "totals": tot,
            "balanced": tot["debit"] == tot["credit"] and tot["closing_debit"] == tot["closing_credit"]}


def ledger_card(db: Session, account: LedgerAccount, date_from: date, date_to: date) -> dict[str, Any]:
    start = opening_from(account, date_from)
    cond = [JournalLine.account_id == account.id, JournalEntry.entry_date < date_from]
    if start:
        cond.append(JournalEntry.entry_date >= start)
    od, oc = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id).where(*cond)).one()
    opening = natural(account.account_type, Decimal(od), Decimal(oc))
    rows = db.execute(select(JournalLine, JournalEntry, Relation.name)
                      .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                      .outerjoin(Relation, Relation.id == func.coalesce(JournalLine.relation_id, JournalEntry.relation_id))
                      .where(JournalLine.account_id == account.id, JournalEntry.entry_date >= date_from,
                             JournalEntry.entry_date <= date_to)
                      .order_by(JournalEntry.entry_date, JournalEntry.id, JournalLine.id)).all()
    balance = opening
    lines = []
    total_d = total_c = ZERO
    for line, entry, rel_name in rows:
        balance += natural(account.account_type, line.debit, line.credit)
        total_d += line.debit
        total_c += line.credit
        lines.append({"entry_id": entry.id, "number": entry.number, "journal": entry.journal.value, "date": entry.entry_date,
                      "description": line.description or entry.description, "relation_name": rel_name,
                      "debit": line.debit, "credit": line.credit, "balance": balance,
                      "source_type": entry.source_type, "source_id": entry.source_id})
    return {"account": {"id": account.id, "code": account.code, "name": account.name, "account_type": account.account_type.value},
            "date_from": date_from, "date_to": date_to, "opening": opening, "lines": lines,
            "total_debit": total_d, "total_credit": total_c, "closing": balance}


def profit_loss(db: Session, date_from: date, date_to: date) -> dict[str, Any]:
    sums = _sums(db, date_from, date_to)
    groups: dict[str, dict[str, Any]] = {}
    revenue = costs = ZERO
    for acc in _accounts(db):
        if acc.account_type not in PL_TYPES or acc.id not in sums:
            continue
        amount = natural(acc.account_type, *sums[acc.id])
        if amount == 0:
            continue
        side = "revenue" if acc.account_type == AccountType.REVENUE else "costs"
        g = groups.setdefault(f"{side}:{acc.category}", {"side": side, "category": acc.category or "Overig", "total": ZERO, "accounts": []})
        g["accounts"].append({"account_id": acc.id, "code": acc.code, "name": acc.name, "amount": amount})
        g["total"] += amount
        if side == "revenue":
            revenue += amount
        else:
            costs += amount
    return {"date_from": date_from, "date_to": date_to, "groups": list(groups.values()),
            "revenue": revenue, "costs": costs, "result": revenue - costs}


def balance_sheet(db: Session, as_of: date) -> dict[str, Any]:
    sums = _sums(db, None, as_of)
    year_start = date(as_of.year, 1, 1)
    current = profit_loss(db, year_start, as_of)["result"]
    earlier = profit_loss(db, date(1900, 1, 1), year_start - timedelta(days=1))["result"]
    sides: dict[str, list[dict[str, Any]]] = {"assets": [], "liabilities": []}
    totals = {"assets": ZERO, "liabilities": ZERO}
    cats: dict[tuple[str, str], dict[str, Any]] = {}
    for acc in _accounts(db):
        if acc.account_type not in BALANCE_TYPES or acc.id not in sums:
            continue
        amount = natural(acc.account_type, *sums[acc.id])
        if amount == 0:
            continue
        side = "assets" if acc.account_type == AccountType.ASSET else "liabilities"
        key = (side, acc.category or "Overig")
        if key not in cats:
            cats[key] = {"category": key[1], "total": ZERO, "accounts": []}
            sides[side].append(cats[key])
        cats[key]["accounts"].append({"account_id": acc.id, "code": acc.code, "name": acc.name, "amount": amount})
        cats[key]["total"] += amount
        totals[side] += amount
    equity_key = ("liabilities", "Eigen vermogen")
    if equity_key not in cats:
        cats[equity_key] = {"category": "Eigen vermogen", "total": ZERO, "accounts": []}
        sides["liabilities"].insert(0, cats[equity_key])
    eq = cats[equity_key]
    if earlier:
        eq["accounts"].append({"account_id": None, "code": "", "name": "Resultaat voorgaande jaren (nog niet verwerkt)", "amount": earlier})
    eq["accounts"].append({"account_id": None, "code": "", "name": f"Resultaat {as_of.year} tot en met {as_of.strftime('%d-%m-%Y')}",
                           "amount": current})
    eq["total"] += earlier + current
    totals["liabilities"] += earlier + current
    order = {"Eigen vermogen": 0}
    sides["liabilities"].sort(key=lambda c: order.get(c["category"], 1))
    return {"as_of": as_of, "assets": sides["assets"], "liabilities": sides["liabilities"],
            "total_assets": totals["assets"], "total_liabilities": totals["liabilities"],
            "balanced": totals["assets"] == totals["liabilities"], "result_current_year": current}


# ---- Aging (ouderdomsanalyse) -----------------------------------------------------------

BUCKETS = [("not_due", None), ("d0_30", 30), ("d31_60", 60), ("d61_90", 90), ("d90_plus", None)]


def _bucket(days_late: int) -> str:
    if days_late <= 0:
        return "not_due"
    if days_late <= 30:
        return "d0_30"
    if days_late <= 60:
        return "d31_60"
    if days_late <= 90:
        return "d61_90"
    return "d90_plus"


def aging(db: Session, kind: str, as_of: date) -> dict[str, Any]:
    """Open items per relation on a date, using payments up to that date."""
    if kind == "debtors":
        docs = db.scalars(select(SalesInvoice).where(SalesInvoice.status != InvoiceStatus.CONCEPT,
                                                     SalesInvoice.invoice_date <= as_of)).all()
        paid = dict(db.execute(select(SalesPayment.invoice_id, func.sum(SalesPayment.amount))
                               .where(SalesPayment.payment_date <= as_of).group_by(SalesPayment.invoice_id)).all())
        credited: dict[int, Decimal] = defaultdict(lambda: ZERO)
        for c in docs:
            if c.kind == InvoiceKind.CREDIT and c.credited_invoice_id:
                credited[c.credited_invoice_id] += -c.total_gross
        items = []
        for d in docs:
            if d.kind == InvoiceKind.CREDIT:
                continue
            open_amount = d.total_gross - Decimal(paid.get(d.id) or 0) - credited[d.id]
            if open_amount != 0:
                items.append((d.relation_id, d.number or "", d.invoice_date, d.due_date, open_amount, f"/facturen/{d.id}"))
    else:
        docs = db.scalars(select(PurchaseInvoice).where(PurchaseInvoice.status != PurchaseStatus.CONCEPT,
                                                        PurchaseInvoice.invoice_date <= as_of)).all()
        paid = dict(db.execute(select(PurchasePayment.invoice_id, func.sum(PurchasePayment.amount))
                               .where(PurchasePayment.payment_date <= as_of).group_by(PurchasePayment.invoice_id)).all())
        items = [(d.relation_id, d.supplier_invoice_number, d.invoice_date, d.due_date,
                  d.total_gross - Decimal(paid.get(d.id) or 0), f"/inkoop/{d.id}") for d in docs]
        items = [i for i in items if i[4] != 0]
    names = dict(db.execute(select(Relation.id, Relation.name).where(Relation.id.in_({i[0] for i in items}))).all())
    per_rel: dict[int, dict[str, Any]] = {}
    totals = {b: ZERO for b, _ in BUCKETS} | {"total": ZERO}
    for rel_id, number, inv_date, due, amount, link in sorted(items, key=lambda i: i[3]):
        b = _bucket((as_of - due).days)
        r = per_rel.setdefault(rel_id, {"relation_id": rel_id, "relation_name": names.get(rel_id, ""), "total": ZERO,
                                        **{k: ZERO for k, _ in BUCKETS}, "items": []})
        r[b] += amount
        r["total"] += amount
        totals[b] += amount
        totals["total"] += amount
        r["items"].append({"number": number, "invoice_date": inv_date, "due_date": due, "open_amount": amount,
                           "days_late": max((as_of - due).days, 0), "bucket": b, "link": link})
    return {"kind": kind, "as_of": as_of, "relations": sorted(per_rel.values(), key=lambda r: -r["total"]), "totals": totals}


# ---- Dashboard -------------------------------------------------------------------------

def _role_balance(db: Session, roles: list[str], as_of: date) -> Decimal:
    d, c = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                      .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                      .join(LedgerAccount, LedgerAccount.id == JournalLine.account_id)
                      .where(LedgerAccount.system_role.in_(roles), JournalEntry.entry_date <= as_of)).one()
    return Decimal(d) - Decimal(c)


def dashboard(db: Session, year: int, today: date) -> dict[str, Any]:
    month = func.extract("month", JournalEntry.entry_date)
    rows = db.execute(
        select(month, LedgerAccount.account_type,
               func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(LedgerAccount, LedgerAccount.id == JournalLine.account_id)
        .where(LedgerAccount.account_type.in_(PL_TYPES), func.extract("year", JournalEntry.entry_date) == year)
        .group_by(month, LedgerAccount.account_type)).all()
    months = [{"month": m, "revenue": ZERO, "costs": ZERO} for m in range(1, 13)]
    for m, typ, d, c in rows:
        slot = months[int(m) - 1]
        if typ == AccountType.REVENUE:
            slot["revenue"] += Decimal(c) - Decimal(d)
        else:
            slot["costs"] += Decimal(d) - Decimal(c)
    for slot in months:
        slot["result"] = slot["revenue"] - slot["costs"]
    vat_roles = ["vat_receivable", "vat_payable_high", "vat_payable_low", "vat_payable_reverse", "vat_payable_other", "vat_settlement"]
    cutoff = today if today.year == year else date(year, 12, 31)
    this_month = months[cutoff.month - 1] if cutoff.year == year else {"revenue": ZERO, "costs": ZERO}
    open_sales = and_(SalesInvoice.kind == InvoiceKind.INVOICE,
                      SalesInvoice.status.in_([InvoiceStatus.FINAL, InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID]))
    overdue_sales = db.scalar(select(func.count()).where(open_sales, SalesInvoice.due_date < today)) or 0
    overdue_purchases = db.scalar(select(func.count()).where(
        PurchaseInvoice.status.in_([PurchaseStatus.OPEN, PurchaseStatus.PARTIALLY_PAID]), PurchaseInvoice.due_date < today)) or 0
    concept_sales = db.scalar(select(func.count()).where(SalesInvoice.status == InvoiceStatus.CONCEPT)) or 0
    concept_purchases = db.scalar(select(func.count()).where(PurchaseInvoice.status == PurchaseStatus.CONCEPT)) or 0
    return {
        "year": year, "months": months,
        "revenue_year": sum((m["revenue"] for m in months), ZERO), "costs_year": sum((m["costs"] for m in months), ZERO),
        "result_year": sum((m["result"] for m in months), ZERO),
        "revenue_month": this_month["revenue"], "costs_month": this_month["costs"],
        "receivables": _role_balance(db, ["debtors"], cutoff),
        "payables": -_role_balance(db, ["creditors"], cutoff),
        "vat_balance": -_role_balance(db, vat_roles, cutoff),   # positive = to pay to the Belastingdienst
        "liquid": _role_balance(db, ["bank", "cash"], cutoff),
        "overdue_sales": overdue_sales, "overdue_purchases": overdue_purchases,
        "concept_sales": concept_sales, "concept_purchases": concept_purchases,
    }


