"""Double-entry booking engine.

Every financial event becomes one journal entry (journaalpost) whose debits equal its credits.
Amounts are passed signed: positive = debit, negative = credit. Entries are never changed; a
correction is a reversing entry. The database checks balance and immutability as well.
"""
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.money import ZERO, to_money
from app.models.journal import Journal, JournalEntry, JournalLine
from app.models.ledger import LedgerAccount
from app.services.numbering import next_sequence

PREFIX = {Journal.SALES: "VK", Journal.PURCHASE: "IK", Journal.BANK: "BNK", Journal.CASH: "KAS",
          Journal.MEMORIAL: "MEM", Journal.OPENING: "BEG", Journal.CLOSING: "AFS"}

# Checks other modules add (locked book years and VAT periods). fn(db, entry_date, journal, lines) -> str | None
BEFORE_POST_CHECKS: list = []


@dataclass
class Line:
    account_id: int
    amount: Decimal           # + debit, - credit
    description: str = ""
    vat_code: str | None = None
    relation_id: int | None = None


def account_id(db: Session, role: str) -> int:
    acc = db.scalar(select(LedgerAccount).where(LedgerAccount.system_role == role))
    if acc is None:
        raise AppError(500, "missing_account", f"De grootboekrekening voor '{role}' ontbreekt in het rekeningschema.")
    return acc.id


def _merge(lines: list[Line]) -> list[Line]:
    """Combine lines on the same account/VAT code/relation/description and drop zero amounts."""
    merged: "OrderedDict[tuple, Line]" = OrderedDict()
    for l in lines:
        key = (l.account_id, l.vat_code, l.relation_id, l.description, l.amount >= 0)
        if key in merged:
            merged[key].amount += l.amount
        else:
            merged[key] = Line(l.account_id, l.amount, l.description, l.vat_code, l.relation_id)
    return [l for l in merged.values() if to_money(l.amount) != ZERO]


def post(db: Session, journal: Journal, entry_date: date, description: str, lines: list[Line], user_id: int | None,
         source_type: str | None = None, source_id: int | None = None, relation_id: int | None = None,
         reverses_entry_id: int | None = None) -> JournalEntry:
    for check in BEFORE_POST_CHECKS:
        problem = check(db, entry_date, journal, lines)
        if problem:
            raise AppError(409, "period_locked", problem)
    lines = _merge([Line(l.account_id, to_money(l.amount), l.description, l.vat_code, l.relation_id) for l in lines])
    total = sum((l.amount for l in lines), ZERO)
    if total != ZERO:
        raise AppError(422, "unbalanced", f"De boeking is niet in evenwicht: debet en credit verschillen {abs(total)}.")
    if len(lines) < 2:
        raise AppError(422, "too_few_lines", "Een boeking heeft minimaal twee regels nodig.")
    seq = next_sequence(db, f"journal_{journal.value}", entry_date.year)
    entry = JournalEntry(number=f"{PREFIX[journal]}{entry_date.year}-{seq:04d}", journal=journal, entry_date=entry_date,
                         description=description[:300], source_type=source_type, source_id=source_id,
                         relation_id=relation_id, reverses_entry_id=reverses_entry_id, created_by=user_id)
    entry.lines = [JournalLine(account_id=l.account_id, description=l.description[:300], vat_code=l.vat_code,
                               relation_id=l.relation_id,
                               debit=l.amount if l.amount > 0 else ZERO, credit=-l.amount if l.amount < 0 else ZERO)
                   for l in lines]
    db.add(entry)
    db.flush()
    return entry


def reverse(db: Session, entry: JournalEntry, entry_date: date, user_id: int | None, reason: str) -> JournalEntry:
    if db.scalar(select(JournalEntry.id).where(JournalEntry.reverses_entry_id == entry.id)):
        raise AppError(409, "already_reversed", "Deze boeking is al tegengeboekt.")
    if entry.reverses_entry_id:
        raise AppError(409, "is_reversal", "Een tegenboeking kan niet zelf worden tegengeboekt.")
    lines = [Line(l.account_id, l.credit - l.debit, l.description, l.vat_code, l.relation_id) for l in entry.lines]
    return post(db, entry.journal, entry_date, f"Tegenboeking {entry.number}: {reason}", lines, user_id,
                source_type=entry.source_type, source_id=entry.source_id, relation_id=entry.relation_id,
                reverses_entry_id=entry.id)


def has_entry(db: Session, source_type: str, source_id: int) -> bool:
    return db.scalar(select(JournalEntry.id).where(JournalEntry.source_type == source_type,
                                                   JournalEntry.source_id == source_id).limit(1)) is not None
