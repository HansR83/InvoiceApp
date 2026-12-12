"""Dutch formatting for documents: € 1.234,56 and dd-mm-yyyy."""
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.core.money import to_money

AMS = ZoneInfo("Europe/Amsterdam")


def money(value: Decimal | int | str | None, symbol: bool = True) -> str:
    if value is None:
        return ""
    v = to_money(Decimal(value))
    sign = "-" if v < 0 else ""
    whole, frac = f"{abs(v):.2f}".split(".")
    groups = []
    while whole:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    text = f"{sign}{'.'.join(groups)},{frac}"
    return f"€ {text}" if symbol else text


def number(value: Decimal | int | str | None) -> str:
    """Quantity without trailing zeros: 2 -> '2', 1.5 -> '1,5'."""
    if value is None:
        return ""
    v = Decimal(value).normalize()
    text = f"{v:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


def percentage(value: Decimal | str | None) -> str:
    return f"{number(value)}%" if value is not None else ""


def dmy(value: date | datetime | str | None) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        value = date.fromisoformat(value[:10])
    if isinstance(value, datetime):
        value = value.astimezone(AMS).date()
    return value.strftime("%d-%m-%Y")


def wik_collection_costs(principal: Decimal) -> Decimal:
    """Statutory extrajudicial collection costs for consumers (Besluit vergoeding voor
    buitengerechtelijke incassokosten), excl. VAT. Check the current amounts."""
    tiers = [(Decimal(2500), Decimal("0.15")), (Decimal(2500), Decimal("0.10")), (Decimal(5000), Decimal("0.05")),
             (Decimal(190000), Decimal("0.01")), (None, Decimal("0.005"))]
    rest, total = principal, Decimal(0)
    for size, pct in tiers:
        if rest <= 0:
            break
        part = rest if size is None else min(rest, size)
        total += part * pct
        rest -= part
    return to_money(min(max(total, Decimal(40)), Decimal(6775)))
