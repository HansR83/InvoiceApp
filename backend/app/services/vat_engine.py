"""VAT calculation. Pure functions, no database access, fully deterministic.

Rule (Dutch practice, and what the spec asks): VAT is calculated and rounded per line
(ROUND_HALF_UP, 2 decimals), then the line amounts are totalled per VAT code. Negative
amounts (credit invoices) round symmetrically, away from zero, so a credit note mirrors
the original invoice exactly.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from decimal import Decimal

from app.core.money import to_money
from app.core.validators import is_eu
from app.models.crm import CustomerType
from app.models.vat import VatKind

HUNDRED = Decimal(100)


@dataclass(frozen=True)
class RateInfo:
    code: str
    kind: VatKind
    percentage: Decimal
    sales_rubriek: str | None = None
    invoice_text: str | None = None
    requires_customer_vat_id: bool = False


@dataclass(frozen=True)
class LineInput:
    quantity: Decimal
    unit_price: Decimal            # excl. VAT
    rate: RateInfo
    discount_percentage: Decimal = Decimal(0)


@dataclass(frozen=True)
class LineResult:
    net: Decimal                   # taxable amount excl. VAT
    vat: Decimal
    gross: Decimal
    rate: RateInfo


@dataclass
class RateTotal:
    rate: RateInfo
    net: Decimal = Decimal("0.00")
    vat: Decimal = Decimal("0.00")


@dataclass
class InvoiceTotals:
    lines: list[LineResult]
    per_rate: list[RateTotal]
    net: Decimal
    vat: Decimal
    gross: Decimal
    invoice_texts: list[str] = field(default_factory=list)


def calc_line(line: LineInput, kor: bool = False) -> LineResult:
    if any(isinstance(v, float) for v in (line.quantity, line.unit_price, line.discount_percentage)):
        raise TypeError("Use Decimal, never float")
    factor = (HUNDRED - line.discount_percentage) / HUNDRED
    net = to_money(line.quantity * line.unit_price * factor)
    vat = Decimal("0.00") if kor else to_money(net * line.rate.percentage / HUNDRED)
    return LineResult(net=net, vat=vat, gross=net + vat, rate=line.rate)


def calc_invoice(lines: list[LineInput], kor: bool = False) -> InvoiceTotals:
    """KOR: no VAT is charged on any line (the KOR exemption text goes on the invoice)."""
    results = [calc_line(line, kor) for line in lines]
    per: OrderedDict[str, RateTotal] = OrderedDict()
    texts: list[str] = []
    for r in results:
        t = per.setdefault(r.rate.code, RateTotal(rate=r.rate))
        t.net += r.net
        t.vat += r.vat
        if r.rate.invoice_text and r.rate.invoice_text not in texts:
            texts.append(r.rate.invoice_text)
    net = sum((r.net for r in results), Decimal("0.00"))
    vat = sum((r.vat for r in results), Decimal("0.00"))
    return InvoiceTotals(lines=results, per_rate=list(per.values()), net=net, vat=vat, gross=net + vat,
                         invoice_texts=texts)


def suggest_vat_code(
    customer_type: CustomerType,
    item_default: str,
    *,
    customer_country: str = "NL",
    has_valid_vat_id: bool = False,
) -> str:
    """Suggest a sales VAT code from the customer type. The user can always override it.

    - Exempt (VRIJ) items stay exempt.
    - EU business customer with a (valid) VAT ID in another member state: ICP.
    - Customer outside the EU: EXPORT.
    - Everyone else (NL business, private customers, EU customers without a VAT ID): the item's code.
      Note: for EU private customers above the EU distance-selling threshold, OSS rules apply;
      that is not handled automatically.
    """
    if item_default == "VRIJ":
        return item_default
    if customer_type == CustomerType.EU_BUSINESS and has_valid_vat_id and customer_country != "NL":
        return "ICP"
    if customer_type == CustomerType.NON_EU or (customer_country and not is_eu(customer_country)):
        return "EXPORT"
    return item_default
