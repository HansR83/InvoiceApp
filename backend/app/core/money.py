"""Money helpers. Money is always Decimal in code and NUMERIC(14,2) in the database."""
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Numeric

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
MoneyType = Numeric(14, 2)


def to_money(value: Decimal | int | str) -> Decimal:
    if isinstance(value, float):  # guard: floats are never allowed for money
        raise TypeError("Use Decimal or str for money, never float")
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def money_json(value: "object") -> "object":
    """Prepare report data for JSON: Decimals become "1234.50" strings, never floats."""
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, dict):
        return {k: money_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [money_json(v) for v in value]
    return value
