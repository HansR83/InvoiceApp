from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.crm import CustomerType
from app.models.vat import VatKind
from app.schemas.common import Str


class VatRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    description: str
    kind: VatKind
    percentage: Decimal
    valid_from: date
    valid_to: date | None
    sales_rubriek: str | None
    purchase_rubriek: str | None
    invoice_text: str | None
    requires_customer_vat_id: bool
    is_active: bool


class VatRateCreate(BaseModel):
    code: Str = Field(min_length=1, max_length=20, pattern=r"^[A-Z0-9_]+$")
    description: Str = Field(min_length=1, max_length=200)
    kind: VatKind
    percentage: Decimal = Field(ge=0, le=100, decimal_places=2)
    valid_from: date
    valid_to: date | None = None
    sales_rubriek: str | None = Field(default=None, pattern=r"^(1[a-e]|2a|3[a-c])$")
    purchase_rubriek: str | None = Field(default=None, pattern=r"^(2a|4[ab])$")
    invoice_text: str | None = Field(default=None, max_length=300)
    requires_customer_vat_id: bool = False


class VatRateUpdate(BaseModel):
    description: Str | None = Field(default=None, min_length=1, max_length=200)
    valid_to: date | None = None
    invoice_text: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None


class LineCalcIn(BaseModel):
    quantity: Decimal
    unit_price: Decimal
    vat_code: str
    discount_percentage: Decimal = Decimal(0)


class CalcIn(BaseModel):
    date: date
    lines: list[LineCalcIn] = Field(max_length=500)


class RateTotalOut(BaseModel):
    code: str
    percentage: Decimal
    net: Decimal
    vat: Decimal


class LineCalcOut(BaseModel):
    net: Decimal
    vat: Decimal
    gross: Decimal


class CalcOut(BaseModel):
    lines: list[LineCalcOut]
    per_rate: list[RateTotalOut]
    net: Decimal
    vat: Decimal
    gross: Decimal
    invoice_texts: list[str]
    kor: bool


class SuggestOut(BaseModel):
    vat_code: str


class SuggestIn(BaseModel):
    customer_type: CustomerType
    item_vat_code: str
    country: str = "NL"
    has_valid_vat_id: bool = False
