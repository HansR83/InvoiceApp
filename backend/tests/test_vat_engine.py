from decimal import Decimal as D

import pytest

from app.models.crm import CustomerType
from app.models.vat import VatKind
from app.services.vat_engine import LineInput, RateInfo, calc_invoice, calc_line, suggest_vat_code

HOOG = RateInfo("HOOG", VatKind.STANDARD, D("21.00"), "1a")
LAAG = RateInfo("LAAG", VatKind.STANDARD, D("9.00"), "1b")
ICP = RateInfo("ICP", VatKind.ICP, D("0.00"), "3b", "Intracommunautaire levering, btw verlegd", True)
VERLEGD = RateInfo("VERLEGD_NL", VatKind.REVERSE_NL, D("0.00"), "1e", "Btw verlegd", True)


def line(q, p, rate=HOOG, disc="0"):
    return LineInput(quantity=D(q), unit_price=D(p), rate=rate, discount_percentage=D(disc))


def test_simple_line():
    r = calc_line(line("2", "50.00"))
    assert (r.net, r.vat, r.gross) == (D("100.00"), D("21.00"), D("121.00"))


def test_half_up_rounding_of_vat():
    # 0.10 * 21% = 0.021 -> 0.02 ; 0.50 * 21% = 0.105 -> 0.11 (half up, not bankers)
    assert calc_line(line("1", "0.10")).vat == D("0.02")
    assert calc_line(line("1", "0.50")).vat == D("0.11")
    # 2.50 * 9% = 0.225 -> 0.23
    assert calc_line(line("1", "2.50", LAAG)).vat == D("0.23")


def test_half_up_rounding_of_net():
    # 3 * 0.335 = 1.005 -> 1.01
    assert calc_line(line("3", "0.335")).net == D("1.01")


def test_per_line_rounding_then_total_is_deterministic():
    # Three lines of 0.50 at 21%: per line 0.105 -> 0.11, total 0.33.
    # (Rounding the invoice total instead would give 1.50 * 21% = 0.315 -> 0.32.)
    t = calc_invoice([line("1", "0.50")] * 3)
    assert t.vat == D("0.33")
    assert t.net == D("1.50") and t.gross == D("1.83")
    # Same input, same output, every time.
    assert calc_invoice([line("1", "0.50")] * 3) == t


def test_totals_per_rate_keep_order_and_sum():
    t = calc_invoice([line("1", "100"), line("2", "10", LAAG), line("1", "5.55")])
    per = {r.rate.code: (r.net, r.vat) for r in t.per_rate}
    assert per == {"HOOG": (D("105.55"), D("22.17")), "LAAG": (D("20.00"), D("1.80"))}
    assert [r.rate.code for r in t.per_rate] == ["HOOG", "LAAG"]
    assert t.vat == sum(v for _, v in per.values())


def test_credit_mirrors_invoice_exactly():
    inv = calc_invoice([line("3", "0.335"), line("1", "0.50"), line("7", "1.99", LAAG)])
    cred = calc_invoice([line("-3", "0.335"), line("-1", "0.50"), line("-7", "1.99", LAAG)])
    assert cred.net == -inv.net and cred.vat == -inv.vat and cred.gross == -inv.gross


def test_discount():
    r = calc_line(line("1", "99.99", disc="10"))
    assert r.net == D("89.99")  # 89.991 -> 89.99
    assert r.vat == D("18.90")  # 18.8979 -> 18.90


def test_kor_charges_no_vat():
    t = calc_invoice([line("1", "100"), line("1", "50", LAAG)], kor=True)
    assert t.vat == D("0.00") and t.gross == D("150.00")


def test_zero_rated_codes_have_invoice_texts():
    t = calc_invoice([line("1", "100", ICP), line("1", "10", VERLEGD), line("1", "1", ICP)])
    assert t.vat == D("0.00")
    assert t.invoice_texts == ["Intracommunautaire levering, btw verlegd", "Btw verlegd"]


def test_float_is_rejected():
    with pytest.raises(TypeError):
        calc_line(LineInput(quantity=1.5, unit_price=D("1"), rate=HOOG))  # type: ignore[arg-type]


@pytest.mark.parametrize("ctype,country,valid,item,expected", [
    (CustomerType.NL, "NL", False, "HOOG", "HOOG"),
    (CustomerType.PRIVATE, "NL", False, "LAAG", "LAAG"),
    (CustomerType.EU_BUSINESS, "DE", True, "HOOG", "ICP"),
    (CustomerType.EU_BUSINESS, "DE", False, "HOOG", "HOOG"),   # no valid VAT ID: Dutch VAT
    (CustomerType.NON_EU, "US", False, "HOOG", "EXPORT"),
    (CustomerType.PRIVATE, "CH", False, "HOOG", "EXPORT"),
    (CustomerType.EU_BUSINESS, "BE", True, "VRIJ", "VRIJ"),      # exempt stays exempt
])
def test_suggest_vat_code(ctype, country, valid, item, expected):
    assert suggest_vat_code(ctype, item, customer_country=country, has_valid_vat_id=valid) == expected
