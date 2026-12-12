"""Gap-free document numbering.

The counter row is locked with SELECT ... FOR UPDATE inside the caller's transaction, so two
concurrent finalizations can never get the same number, and a rolled-back transaction also
rolls back the counter: no gaps."""
import re

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.settings import NumberSequence

_TOKEN = re.compile(r"\{(YYYY|YY|0+|N)\}")


def validate_format(fmt: str) -> str:
    tokens = _TOKEN.findall(fmt)
    if not any(t == "N" or set(t) == {"0"} for t in tokens):
        raise ValueError("Het nummerformaat moet een volgnummer bevatten, bijvoorbeeld {0000}.")
    leftover = _TOKEN.sub("", fmt)
    if "{" in leftover or "}" in leftover:
        raise ValueError("Onbekend onderdeel in het nummerformaat. Gebruik {YYYY}, {YY}, {0000} of {N}.")
    if len(fmt) > 50:
        raise ValueError("Het nummerformaat is te lang.")
    return fmt


def format_number(fmt: str, year: int, seq: int) -> str:
    def repl(m: re.Match[str]) -> str:
        t = m.group(1)
        if t == "YYYY":
            return f"{year:04d}"
        if t == "YY":
            return f"{year % 100:02d}"
        if t == "N":
            return str(seq)
        return str(seq).zfill(len(t))
    return _TOKEN.sub(repl, fmt)


def next_sequence(db: Session, scope: str, year: int) -> int:
    db.execute(insert(NumberSequence).values(scope=scope, year=year, last_value=0)
               .on_conflict_do_nothing(index_elements=["scope", "year"]))
    row = db.scalars(select(NumberSequence)
                     .where(NumberSequence.scope == scope, NumberSequence.year == year)
                     .with_for_update()).one()
    row.last_value += 1
    db.flush()
    return row.last_value
