import pytest
from sqlalchemy import select

from app.core import validators as v
from app.models.settings import NumberSequence
from app.services.numbering import format_number, next_sequence, validate_format


@pytest.mark.parametrize("fmt,year,seq,expected", [
    ("{YYYY}-{0000}", 2026, 7, "2026-0007"),
    ("F{YY}{000}", 2026, 12, "F26012"),
    ("{YYYY}/{N}", 2027, 12345, "2027/12345"),
    ("{0000}", 2026, 12345, "12345"),  # padding never truncates
])
def test_format_number(fmt, year, seq, expected):
    assert format_number(fmt, year, seq) == expected


@pytest.mark.parametrize("bad", ["{YYYY}", "INV-{XX}-{0000}", "{YYYY}-{0000}}"])
def test_invalid_formats(bad):
    with pytest.raises(ValueError):
        validate_format(bad)


def test_sequence_is_gap_free_and_per_year(db):
    assert [next_sequence(db, "invoice", 2026) for _ in range(3)] == [1, 2, 3]
    assert next_sequence(db, "invoice", 2027) == 1
    assert next_sequence(db, "credit", 2026) == 1


def test_rolled_back_number_is_reused(db):
    next_sequence(db, "invoice", 2030)
    sp = db.begin_nested()
    assert next_sequence(db, "invoice", 2030) == 2
    sp.rollback()  # e.g. finalization failed: the number must not be lost
    assert next_sequence(db, "invoice", 2030) == 2
    assert db.scalar(select(NumberSequence.last_value).where(NumberSequence.year == 2030)) == 2


def test_iban():
    assert v.normalize_iban("nl91 abna 0417 1643 00") == "NL91ABNA0417164300"
    with pytest.raises(ValueError):
        v.normalize_iban("NL91ABNA0417164301")


def test_kvk_and_vat():
    assert v.normalize_kvk("1234 5678") == "12345678"
    with pytest.raises(ValueError):
        v.normalize_kvk("1234567")
    assert v.normalize_vat_number("nl 8888.88.888.B01") == "NL888888888B01"
    with pytest.raises(ValueError):
        v.normalize_vat_number("NL12345")
    assert v.normalize_vat_number("DE123456789") == "DE123456789"


def test_postal_code():
    assert v.normalize_postal_code("1234ab") == "1234 AB"
    assert v.normalize_postal_code("10115", "DE") == "10115"
    with pytest.raises(ValueError):
        v.normalize_postal_code("123", "NL")
