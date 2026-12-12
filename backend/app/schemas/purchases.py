from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.purchases import PurchaseStatus
from app.models.sales import PaymentMethod
from app.schemas.common import Str


class PurchaseLineIn(BaseModel):
    description: str = Field(default="", max_length=2000)
    net_amount: Decimal = Field(max_digits=14, decimal_places=2)
    vat_code: Str = Field(max_length=20)
    reverse_rate_code: Str | None = Field(default=None, max_length=20)
    vat_amount: Decimal | None = Field(default=None, max_digits=14, decimal_places=2)  # set = take it from the invoice
    account_id: int
    item_id: int | None = None
    quantity: Decimal | None = Field(default=None, max_digits=14, decimal_places=3)


class PurchaseIn(BaseModel):
    relation_id: int
    supplier_invoice_number: Str = Field(min_length=1, max_length=60)
    invoice_date: date
    due_date: date | None = None
    description: Str = Field(default="", max_length=300)
    lines: list[PurchaseLineIn] = Field(default_factory=list, max_length=200)


class PurchaseLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    description: str
    net_amount: Decimal
    vat_code: str
    reverse_rate_code: str | None
    vat_percentage: Decimal
    vat_amount: Decimal
    vat_override: bool
    account_id: int
    item_id: int | None
    quantity: Decimal | None


class PurchasePaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    payment_date: date
    amount: Decimal
    method: PaymentMethod
    reference: str
    reverses_payment_id: int | None
    created_at: datetime


class PurchaseListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: PurchaseStatus
    relation_id: int
    relation_name: str = ""
    supplier_invoice_number: str
    invoice_date: date
    due_date: date
    description: str
    total_net: Decimal
    total_vat: Decimal
    total_reverse_vat: Decimal
    total_gross: Decimal
    amount_paid: Decimal
    open_amount: Decimal
    overdue: bool = False
    has_document: bool = False


class PurchaseOut(PurchaseListItem):
    document_id: int | None
    document_mime: str | None = None
    booked_at: datetime | None
    journal_entry_id: int | None = None
    created_at: datetime
    lines: list[PurchaseLineOut]
    payments: list[PurchasePaymentOut] = []
    problems: list[str] = []


class PurchasePaymentIn(BaseModel):
    payment_date: date
    amount: Decimal = Field(max_digits=14, decimal_places=2)
    method: PaymentMethod = PaymentMethod.BANK
    reference: Str = Field(default="", max_length=200)
