from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.sales import InvoiceKind, InvoiceStatus, PaymentMethod
from app.schemas.common import Str


class LineIn(BaseModel):
    item_id: int | None = None
    description: str = Field(max_length=5000)
    quantity: Decimal = Field(max_digits=14, decimal_places=3)
    unit: Str = Field(default="stuk", max_length=20)
    unit_price: Decimal = Field(max_digits=14, decimal_places=2)
    discount_percentage: Decimal = Field(default=Decimal(0), ge=0, le=100, decimal_places=2)
    vat_code: Str = Field(max_length=20)
    revenue_account_id: int | None = None


class InvoiceIn(BaseModel):
    relation_id: int
    invoice_date: date
    supply_date: date | None = None
    payment_term_days: int | None = Field(default=None, ge=0, le=365)
    reference: Str = Field(default="", max_length=200)
    intro_text: str = Field(default="", max_length=5000)
    footer_text: str = Field(default="", max_length=5000)
    template_id: int | None = None
    lines: list[LineIn] = Field(default_factory=list, max_length=500)


class LineOut(LineIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    position: int
    vat_percentage: Decimal
    net_amount: Decimal
    vat_amount: Decimal


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    payment_date: date
    amount: Decimal
    method: PaymentMethod
    reference: str
    reverses_payment_id: int | None
    created_at: datetime


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    level: int
    sent_at: datetime
    emailed_to: str | None
    document_id: int | None


class InvoiceListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: InvoiceKind
    status: InvoiceStatus
    number: str | None
    relation_id: int
    relation_name: str = ""
    invoice_date: date
    due_date: date
    total_net: Decimal
    total_vat: Decimal
    total_gross: Decimal
    amount_paid: Decimal
    amount_credited: Decimal
    open_amount: Decimal
    overdue: bool = False
    reminder_level: int = 0


class InvoiceOut(InvoiceListItem):
    supply_date: date | None
    payment_term_days: int
    reference: str
    intro_text: str
    footer_text: str
    template_id: int | None
    credited_invoice_id: int | None
    credited_invoice_number: str | None = None
    kor_applied: bool
    snapshot: dict[str, Any] | None
    pdf_document_id: int | None
    finalized_at: datetime | None
    sent_at: datetime | None
    created_at: datetime
    lines: list[LineOut]
    payments: list[PaymentOut] = []
    reminders: list[ReminderOut] = []
    credit_notes: list[InvoiceListItem] = []
    vat_texts: list[str] = []
    problems: list[str] = []


class PaymentIn(BaseModel):
    payment_date: date
    amount: Decimal = Field(max_digits=14, decimal_places=2)
    method: PaymentMethod = PaymentMethod.BANK
    reference: Str = Field(default="", max_length=200)


class EmailIn(BaseModel):
    to: EmailStr | None = None
    subject: Str | None = Field(default=None, max_length=200)
    message: str | None = Field(default=None, max_length=5000)


class ReminderIn(BaseModel):
    level: int = Field(ge=1, le=3)
    send_email: bool = False
    to: EmailStr | None = None


class TemplateIn(BaseModel):
    name: Str = Field(min_length=1, max_length=100)
    is_default: bool = False
    primary_color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    font_family: str = Field(pattern=r"^(Helvetica|Serif|DejaVu Sans)$")
    show_logo: bool = True
    header_text: str = Field(default="", max_length=2000)
    footer_text: str = Field(default="", max_length=2000)
    options: dict[str, bool] = Field(default_factory=dict)

    @field_validator("options")
    @classmethod
    def _opts(cls, v: dict[str, bool]) -> dict[str, bool]:
        allowed = {"show_sku", "show_unit", "show_discount", "show_reference", "show_supply_date", "show_terms"}
        return {k: bool(val) for k, val in v.items() if k in allowed}


class TemplateOut(TemplateIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class ReminderTemplateIn(BaseModel):
    name: Str = Field(min_length=1, max_length=100)
    subject: Str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    days_after_due: int = Field(ge=0, le=365)


class ReminderTemplateOut(ReminderTemplateIn):
    model_config = ConfigDict(from_attributes=True)
    level: int
