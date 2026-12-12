from decimal import Decimal

import pytest

from app.core.money import to_money


@pytest.mark.parametrize("raw,expected", [
    ("1.005", "1.01"), ("1.004", "1.00"), ("-1.005", "-1.01"), ("2.675", "2.68"), (3, "3.00"),
])
def test_round_half_up(raw, expected):
    assert to_money(raw) == Decimal(expected)


def test_float_rejected():
    with pytest.raises(TypeError):
        to_money(1.1)
