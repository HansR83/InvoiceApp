"""Book years (boekjaren) and VAT periods (btw-tijdvakken): creating, closing, reopening, and the
period locks that the journal engine checks before every booking.

Opening balances are not posted as separate entries: the ledger is continuous, so the opening
balance of a year is the closing balance sheet of the previous one. Closing a year posts a
closing entry (AFS) that moves the result and the private accounts to equity, which is what
carries the result forward.
"""
import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.money import ZERO
from app.core.time import utcnow
from app.models.journal import Journal, JournalEntry, JournalLine
from app.models.ledger import AccountType, LedgerAccount
from app.models.periods import BookYear, VatFrequency, VatPeriod, VatPeriodStatus, YearStatus
from app.models.purchases import PurchaseInvoice, PurchaseStatus
from app.models.sales import InvoiceStatus, SalesInvoice
from app.services import audit
from app.services import journal as jr

VAT_ROLES = ("vat_receivable", "vat_payable_high", "vat_payable_low", "vat_payable_reverse", "vat_payable_other")
CLOSE_TO_EQUITY_ROLES = ("private_withdrawals", "private_deposits", "current_result")
MAX_YEAR_DAYS = 731   # a broken first year may be longer than twelve months, but not more than two years


def fmt(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def add_years(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:   # 29 February
        return d.replace(year=d.year + n, day=28)


# ---- Lookups ---------------------------------------------------------------------------

def all_years(db: Session) -> list[BookYear]:
    return list(db.scalars(select(BookYear).order_by(BookYear.start_date)))


def year_for(db: Session, d: date) -> BookYear | None:
    return db.scalar(select(BookYear).where(BookYear.start_date <= d, BookYear.end_date >= d))


def year_start(db: Session, d: date) -> date:
    """Start of the book year that contains d (1 January when there are no book years for it)."""
    y = year_for(db, d)
    return y.start_date if y else date(d.year, 1, 1)


def previous_year(db: Session, y: BookYear) -> BookYear | None:
    return db.scalar(select(BookYear).where(BookYear.end_date < y.start_date).order_by(BookYear.end_date.desc()).limit(1))


def next_year(db: Session, y: BookYear) -> BookYear | None:
    return db.scalar(select(BookYear).where(BookYear.start_date > y.end_date).order_by(BookYear.start_date).limit(1))


def vat_periods_between(db: Session, start: date, end: date) -> list[VatPeriod]:
    return list(db.scalars(select(VatPeriod).where(VatPeriod.end_date >= start, VatPeriod.start_date <= end)
                           .order_by(VatPeriod.start_date)))


def vat_period_for(db: Session, d: date) -> VatPeriod | None:
    return db.scalar(select(VatPeriod).where(VatPeriod.start_date <= d, VatPeriod.end_date >= d))


# ---- Creating ------------------------------------------------------------------------

def _calendar_periods(start: date, end: date, freq: VatFrequency) -> list[tuple[date, date]]:
    step = {VatFrequency.MONTH: 1, VatFrequency.QUARTER: 3, VatFrequency.YEAR: 12}[freq]
    m = ((start.month - 1) // step) * step + 1
    cur = date(start.year, m, 1)
    out = []
    while cur <= end:
        last_month = cur.month + step - 1
        y, lm = cur.year + (last_month - 1) // 12, (last_month - 1) % 12 + 1
        pend = date(y, lm, calendar.monthrange(y, lm)[1])
        out.append((cur, pend))
        cur = pend + timedelta(days=1)
    return out


def ensure_vat_periods(db: Session, start: date, end: date, freq: VatFrequency) -> int:
    """Calendar VAT periods covering [start, end]; periods that overlap existing ones are skipped."""
    made = 0
    for s, e in _calendar_periods(start, end, freq):
        if not vat_periods_between(db, s, e):
            db.add(VatPeriod(start_date=s, end_date=e, frequency=freq))
            made += 1
    db.flush()
    return made


def create_year(db: Session, start: date, end: date, name: str | None, freq: VatFrequency, user_id: int | None) -> BookYear:
    if end < start:
        raise AppError(422, "bad_dates", "De einddatum ligt vóór de begindatum.")
    if (end - start).days + 1 > MAX_YEAR_DAYS:
        raise AppError(422, "too_long", "Een boekjaar mag niet langer zijn dan twee jaar (ook een gebroken eerste boekjaar niet).")
    if (end - start).days < 27:
        raise AppError(422, "too_short", "Een boekjaar moet minimaal een maand duren.")
    clash = db.scalar(select(BookYear).where(BookYear.start_date <= end, BookYear.end_date >= start))
    if clash:
        raise AppError(409, "overlap", f"De periode overlapt boekjaar {clash.name}.")
    years = all_years(db)
    if years:
        last, first = years[-1], years[0]
        if start > last.end_date and start != last.end_date + timedelta(days=1):
            raise AppError(422, "gap", f"Het nieuwe boekjaar moet aansluiten op {last.name}: begin op {fmt(last.end_date + timedelta(days=1))}.")
        if end < first.start_date and end != first.start_date - timedelta(days=1):
            raise AppError(422, "gap", f"Een eerder boekjaar moet eindigen op {fmt(first.start_date - timedelta(days=1))}.")
        if end < first.start_date and first.status == YearStatus.CLOSED:
            raise AppError(409, "closed_after", "Er kan geen boekjaar vóór een afgesloten boekjaar worden toegevoegd.")
    name = (name or "").strip() or (str(start.year) if (start.month, start.day, end.month, end.day) == (1, 1, 12, 31)
                                    and start.year == end.year else f"{start.year}-{end.year}" if start.year != end.year else str(start.year))
    if db.scalar(select(BookYear.id).where(BookYear.name == name)):
        raise AppError(409, "name_taken", f"Er is al een boekjaar met de naam {name}.")
    y = BookYear(name=name, start_date=start, end_date=end, created_by=user_id)
    db.add(y)
    db.flush()
    ensure_vat_periods(db, start, end, freq)
    audit.record(db, user_id=user_id, action="create", entity_type="book_year", entity_id=y.id,
                 new={"name": name, "start_date": start.isoformat(), "end_date": end.isoformat(), "vat_frequency": freq.value})
    return y


def _current_frequency(db: Session) -> VatFrequency:
    last = db.scalar(select(VatPeriod).order_by(VatPeriod.end_date.desc()).limit(1))
    return last.frequency if last else VatFrequency.QUARTER


def _first_activity(db: Session) -> date | None:
    dates = [db.scalar(select(func.min(JournalEntry.entry_date))),
             db.scalar(select(func.min(SalesInvoice.invoice_date))),
             db.scalar(select(func.min(PurchaseInvoice.invoice_date)))]
    dates = [d for d in dates if d]
    return min(dates) if dates else None


def ensure_years(db: Session, through: date | None = None) -> list[BookYear]:
    """Make sure book years exist from the first activity up to `through` (default today).
    Without any book year, calendar years are created; after the last year, the next years
    follow on with the same length of twelve months."""
    through = through or date.today()
    made = []
    years = all_years(db)
    if not years:
        first = min(_first_activity(db) or through, through)
        made.append(create_year(db, date(first.year, 1, 1), date(first.year, 12, 31), None, _current_frequency(db), None))
        years = all_years(db)
    while years[-1].end_date < through:
        start = years[-1].end_date + timedelta(days=1)
        made.append(create_year(db, start, add_years(start, 1) - timedelta(days=1), None, _current_frequency(db), None))
        years = all_years(db)
    return made


# ---- Locks -----------------------------------------------------------------------------

def _vat_account_ids(db: Session) -> set[int]:
    return set(db.scalars(select(LedgerAccount.id).where(LedgerAccount.system_role.in_(VAT_ROLES))))


def lock_problem(db: Session, d: date, touches_vat: bool, create: bool = True) -> str | None:
    y = year_for(db, d)
    if y is None:
        years = all_years(db)
        if years and d < years[0].start_date:
            return f"De datum {fmt(d)} valt vóór het eerste boekjaar ({years[0].name})."
        if create:
            ensure_years(db, d)      # a booking in a new year opens that year automatically
            y = year_for(db, d)
    if y and y.status == YearStatus.CLOSED:
        return f"Boekjaar {y.name} is afgesloten. Boekingen met een datum in dit boekjaar zijn niet meer mogelijk."
    if touches_vat:
        p = vat_period_for(db, d)
        if p and p.status == VatPeriodStatus.FILED:
            return (f"De btw-aangifte over {p.label} is al gedaan. Kies een datum in een open btw-tijdvak, "
                    "of laat de beheerder het tijdvak heropenen (en doe dan een suppletie).")
    return None


def _check_post(db: Session, entry_date: date, journal: Journal, lines: list) -> str | None:
    vat_ids = _vat_account_ids(db)
    touches_vat = journal in (Journal.SALES, Journal.PURCHASE) or any(l.account_id in vat_ids for l in lines)
    return lock_problem(db, entry_date, touches_vat)


# ---- Closing a year --------------------------------------------------------------------

def _balances(db: Session, start: date | None, end: date, account_ids: list[int]) -> dict[int, Decimal]:
    cond = [JournalEntry.entry_date <= end, JournalLine.account_id.in_(account_ids)]
    if start:
        cond.append(JournalEntry.entry_date >= start)
    rows = db.execute(select(JournalLine.account_id, func.sum(JournalLine.debit - JournalLine.credit))
                      .join(JournalEntry, JournalEntry.id == JournalLine.entry_id).where(*cond)
                      .group_by(JournalLine.account_id)).all()
    return {a: Decimal(v) for a, v in rows if v}


def trial_balanced(db: Session, start: date, end: date) -> tuple[Decimal, Decimal]:
    d, c = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                      .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                      .where(JournalEntry.entry_date >= start, JournalEntry.entry_date <= end)).one()
    return Decimal(d), Decimal(c)


def close_checklist(db: Session, y: BookYear) -> list[dict[str, Any]]:
    checks = []
    prev = previous_year(db, y)
    checks.append({"key": "previous_closed", "label": "Het vorige boekjaar is afgesloten",
                   "ok": prev is None or prev.status == YearStatus.CLOSED,
                   "detail": None if prev is None or prev.status == YearStatus.CLOSED else f"Sluit eerst boekjaar {prev.name} af."})
    n_sales = db.scalar(select(func.count()).where(SalesInvoice.status == InvoiceStatus.CONCEPT,
                                                   SalesInvoice.invoice_date >= y.start_date, SalesInvoice.invoice_date <= y.end_date)) or 0
    checks.append({"key": "no_sales_concepts", "label": "Geen conceptfacturen (verkoop) in het boekjaar", "ok": n_sales == 0,
                   "detail": f"{n_sales} conceptfactuur/-facturen: maak ze definitief of verwijder ze." if n_sales else None,
                   "link": "/facturen?status=concept" if n_sales else None})
    n_purch = db.scalar(select(func.count()).where(PurchaseInvoice.status == PurchaseStatus.CONCEPT,
                                                   PurchaseInvoice.invoice_date >= y.start_date, PurchaseInvoice.invoice_date <= y.end_date)) or 0
    checks.append({"key": "no_purchase_concepts", "label": "Geen concept-inkoopfacturen in het boekjaar", "ok": n_purch == 0,
                   "detail": f"{n_purch} concept(en): boek ze of verwijder ze." if n_purch else None,
                   "link": "/inkoop" if n_purch else None})
    open_periods = [p for p in vat_periods_between(db, y.start_date, y.end_date) if p.status != VatPeriodStatus.FILED]
    checks.append({"key": "vat_filed", "label": "Alle btw-aangiften over het boekjaar zijn gedaan", "ok": not open_periods,
                   "detail": ("Nog niet als gedaan gemarkeerd: " + ", ".join(p.label for p in open_periods)) if open_periods else None,
                   "link": "/btw" if open_periods else None})
    d, c = trial_balanced(db, y.start_date, y.end_date)
    checks.append({"key": "trial_balance", "label": "De proefbalans sluit (debet = credit)", "ok": d == c,
                   "detail": None if d == c else f"Debet {d} en credit {c} verschillen."})
    return checks


def closing_lines(db: Session, y: BookYear) -> list[jr.Line]:
    pl_ids = list(db.scalars(select(LedgerAccount.id).where(LedgerAccount.account_type.in_([AccountType.REVENUE, AccountType.EXPENSE]))))
    eq_ids = list(db.scalars(select(LedgerAccount.id).where(LedgerAccount.system_role.in_(CLOSE_TO_EQUITY_ROLES))))
    names = dict(db.execute(select(LedgerAccount.id, LedgerAccount.name)).all())
    lines: list[jr.Line] = []
    for acc, bal in sorted(_balances(db, y.start_date, y.end_date, pl_ids).items()):
        lines.append(jr.Line(acc, -bal, f"Afsluiting {names[acc]}"))
    for acc, bal in sorted(_balances(db, None, y.end_date, eq_ids).items()):
        lines.append(jr.Line(acc, -bal, f"Naar eigen vermogen: {names[acc]}"))
    total = sum((l.amount for l in lines), ZERO)
    if lines:
        lines.append(jr.Line(jr.account_id(db, "equity"), -total, f"Resultaat en privé {y.name} naar eigen vermogen"))
    return lines


def result_of_year(db: Session, y: BookYear) -> Decimal:
    """Profit (positive) or loss of a book year, before its closing entry."""
    pl = db.execute(select(func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0))
                    .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                    .join(LedgerAccount, LedgerAccount.id == JournalLine.account_id)
                    .where(LedgerAccount.account_type.in_([AccountType.REVENUE, AccountType.EXPENSE]),
                           JournalEntry.entry_date >= y.start_date, JournalEntry.entry_date <= y.end_date,
                           JournalEntry.journal != Journal.CLOSING)).scalar()
    return Decimal(pl)


def close_year(db: Session, y: BookYear, user_id: int) -> BookYear:
    if y.status == YearStatus.CLOSED:
        raise AppError(409, "already_closed", f"Boekjaar {y.name} is al afgesloten.")
    failed = [c for c in close_checklist(db, y) if not c["ok"]]
    if failed:
        raise AppError(409, "checklist", "Het boekjaar kan nog niet worden afgesloten: " + "; ".join(c["detail"] or c["label"] for c in failed),
                       {"checks": failed})
    lines = closing_lines(db, y)
    entry = None
    if lines:
        entry = jr.post(db, Journal.CLOSING, y.end_date, f"Afsluiting boekjaar {y.name}", lines, user_id,
                        source_type="book_year", source_id=y.id)
    y.status = YearStatus.CLOSED
    y.closed_at = utcnow()
    y.closed_by = user_id
    y.closing_entry_id = entry.id if entry else None
    db.flush()
    audit.record(db, user_id=user_id, action="close", entity_type="book_year", entity_id=y.id,
                 old={"status": "open"}, new={"status": "closed", "closing_entry": entry.number if entry else None,
                                              "result": str(result_of_year(db, y))})
    return y


def reopen_year(db: Session, y: BookYear, reason: str, user_id: int) -> BookYear:
    if y.status != YearStatus.CLOSED:
        raise AppError(409, "not_closed", f"Boekjaar {y.name} is niet afgesloten.")
    nxt = next_year(db, y)
    if nxt and nxt.status == YearStatus.CLOSED:
        raise AppError(409, "later_closed", f"Heropen eerst boekjaar {nxt.name}: een later boekjaar is al afgesloten.")
    y.status = YearStatus.OPEN
    db.flush()
    reversal = None
    if y.closing_entry_id:
        reversal = jr.reverse(db, db.get(JournalEntry, y.closing_entry_id), y.end_date, user_id, f"heropenen boekjaar ({reason})")
    y.closed_at = None
    y.closed_by = None
    y.closing_entry_id = None
    db.flush()
    audit.record(db, user_id=user_id, action="reopen", entity_type="book_year", entity_id=y.id,
                 old={"status": "closed"}, new={"status": "open", "reversal": reversal.number if reversal else None},
                 note=f"Reden: {reason}")
    return y


# ---- VAT periods -------------------------------------------------------------------------

def _vat_movements(db: Session, p: VatPeriod) -> dict[int, Decimal]:
    ids = list(_vat_account_ids(db))
    rows = db.execute(select(JournalLine.account_id, func.sum(JournalLine.debit - JournalLine.credit))
                      .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                      .where(JournalLine.account_id.in_(ids), JournalEntry.entry_date >= p.start_date,
                             JournalEntry.entry_date <= p.end_date,
                             or_(JournalEntry.source_type.is_(None), JournalEntry.source_type != "vat_period"))
                      .group_by(JournalLine.account_id)).all()
    return {a: Decimal(v) for a, v in rows if v}


def file_vat_period(db: Session, p: VatPeriod, user_id: int) -> VatPeriod:
    """Mark the return as filed: move the period's VAT balances to Afdracht omzetbelasting and lock it."""
    if p.status == VatPeriodStatus.FILED:
        raise AppError(409, "already_filed", f"De aangifte over {p.label} is al als gedaan gemarkeerd.")
    if p.end_date >= date.today():
        raise AppError(409, "not_ended", f"Het tijdvak {p.label} is nog niet voorbij.")
    y = year_for(db, p.end_date)
    if y and y.status == YearStatus.CLOSED:
        raise AppError(409, "year_closed", f"Boekjaar {y.name} is afgesloten.")
    lines = [jr.Line(acc, -bal, f"Btw-aangifte {p.label}") for acc, bal in _vat_movements(db, p).items()]
    entry = None
    if lines:
        total = sum((l.amount for l in lines), ZERO)
        lines.append(jr.Line(jr.account_id(db, "vat_settlement"), -total, f"Af te dragen / terug te vragen btw {p.label}"))
        entry = jr.post(db, Journal.MEMORIAL, p.end_date, f"Btw-aangifte {p.label}", lines, user_id,
                        source_type="vat_period", source_id=p.id)
    p.status = VatPeriodStatus.FILED
    p.filed_at = utcnow()
    p.filed_by = user_id
    p.settlement_entry_id = entry.id if entry else None
    db.flush()
    audit.record(db, user_id=user_id, action="file", entity_type="vat_period", entity_id=p.id,
                 old={"status": "open"}, new={"status": "filed", "entry": entry.number if entry else None})
    return p


def reopen_vat_period(db: Session, p: VatPeriod, reason: str, user_id: int) -> VatPeriod:
    if p.status != VatPeriodStatus.FILED:
        raise AppError(409, "not_filed", f"Het tijdvak {p.label} is niet als gedaan gemarkeerd.")
    y = year_for(db, p.end_date)
    if y and y.status == YearStatus.CLOSED:
        raise AppError(409, "year_closed", f"Heropen eerst boekjaar {y.name}.")
    p.status = VatPeriodStatus.OPEN
    db.flush()
    if p.settlement_entry_id:
        jr.reverse(db, db.get(JournalEntry, p.settlement_entry_id), p.end_date, user_id, f"heropenen btw-tijdvak ({reason})")
    p.filed_at = None
    p.filed_by = None
    p.settlement_entry_id = None
    db.flush()
    audit.record(db, user_id=user_id, action="reopen", entity_type="vat_period", entity_id=p.id,
                 old={"status": "filed"}, new={"status": "open"}, note=f"Reden: {reason}")
    return p


def set_frequency(db: Session, start: date, freq: VatFrequency, user_id: int) -> int:
    """Switch the VAT frequency from `start` on: open, unfiled future periods are replaced."""
    if start.day != 1:
        raise AppError(422, "bad_start", "Een nieuw btw-tijdvak begint op de eerste van een maand.")
    later = list(db.scalars(select(VatPeriod).where(VatPeriod.end_date >= start)))
    if any(p.status == VatPeriodStatus.FILED for p in later):
        raise AppError(409, "filed_later", "Er zijn al aangiften gedaan na deze datum.")
    if any(p.start_date < start for p in later):
        raise AppError(422, "mid_period", "Kies de begindatum van een bestaand btw-tijdvak.")
    for p in later:
        db.delete(p)
    db.flush()
    years = all_years(db)
    end = years[-1].end_date if years else date(start.year, 12, 31)
    n = ensure_vat_periods(db, start, end, freq)
    audit.record(db, user_id=user_id, action="update", entity_type="vat_frequency", entity_id=None,
                 new={"from": start.isoformat(), "frequency": freq.value})
    return n


jr.BEFORE_POST_CHECKS.append(_check_post)
