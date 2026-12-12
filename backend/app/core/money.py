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
