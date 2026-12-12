from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.validators import normalize_postal_code
from app.models.crm import ActivityKind, AddressKind, CustomerType
from app.schemas.common import Bic, Country, Iban, Kvk, Str, VatNumber


class AddressIn(BaseModel):
    kind: AddressKind
    street: Str = Field(default="", max_length=200)
    postal_code: Str = Field(default="", max_length=20)
    city: Str = Field(default="", max_length=100)
    country: Country = "NL"

    @model_validator(mode="after")
    def _pc(self) -> "AddressIn":
        self.postal_code = normalize_postal_code(self.postal_code, self.country)
        return self


class AddressOut(AddressIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class ContactIn(BaseModel):
    name: Str = Field(min_length=1, max_length=200)
    function: Str = Field(default="", max_length=100)
    email: EmailStr | None = None
    phone: Str = Field(default="", max_length=40)

    @field_validator("email", mode="before")
    @classmethod
    def _empty(cls, v: object) -> object:
        return None if v == "" else v


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    function: str
    email: str
    phone: str


def _blank_to_none(v: object) -> object:
    return None if v == "" else v


class RelationIn(BaseModel):
    code: Str | None = Field(default=None, max_length=20)
    name: Str = Field(min_length=1, max_length=200)
    is_company: bool = True
    is_customer: bool = True
    is_supplier: bool = False
    customer_type: CustomerType = CustomerType.NL
    email: EmailStr | None = None
    invoice_email: EmailStr | None = None
    phone: Str = Field(default="", max_length=40)
    website: Str = Field(default="", max_length=200)
    kvk_number: Kvk = ""
    vat_number: VatNumber = ""
    country: Country = "NL"
    language: Literal["nl", "en", "de"] = "nl"
    payment_term_days: int | None = Field(default=None, ge=0, le=365)
    iban: Iban = ""
    bic: Bic = ""
    notes: str = Field(default="", max_length=10000)
    tags: list[Str] = Field(default_factory=list, max_length=20)
    is_active: bool = True
    addresses: list[AddressIn] = Field(default_factory=list, max_length=10)
    contacts: list[ContactIn] = Field(default_factory=list, max_length=50)

    @field_validator("email", "invoice_email", "code", mode="before")
    @classmethod
    def _blank(cls, v: object) -> object:
        return _blank_to_none(v)

    @field_validator("tags")
    @classmethod
    def _tags(cls, tags: list[str]) -> list[str]:
        out: list[str] = []
        for t in tags:
            t = t.strip().lower()[:40]
            if t and t not in out:
                out.append(t)
        return out

    @model_validator(mode="after")
    def _check(self) -> "RelationIn":
        if not (self.is_customer or self.is_supplier):
            raise ValueError("Een relatie is klant, leverancier of beide.")
        if self.customer_type == CustomerType.EU_BUSINESS and self.country == "NL":
            raise ValueError("Een EU-bedrijf moet een land buiten Nederland hebben.")
        if self.customer_type == CustomerType.NL and self.country != "NL":
            raise ValueError("Klanttype 'Nederland' past niet bij een buitenlands adres.")
        return self


class RelationListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str | None
    name: str
    is_company: bool
    is_customer: bool
    is_supplier: bool
    customer_type: CustomerType
    email: str
    phone: str
    city: str = ""
    country: str
    vat_number: str
    tags: list[str]
    is_active: bool
    anonymized_at: datetime | None


class RelationOut(RelationListItem):
    invoice_email: str
    language: str
    website: str
    kvk_number: str
    payment_term_days: int | None
    iban: str
    bic: str
    notes: str
    vies_valid: bool | None
    vies_checked_at: datetime | None
    vies_name: str | None
    vies_address: str | None
    created_at: datetime
    updated_at: datetime
    addresses: list[AddressOut]
    contacts: list[ContactOut]
    has_financial_records: bool = False


class ActivityIn(BaseModel):
    kind: ActivityKind
    occurred_at: datetime | None = None
    subject: Str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=10000)

    @model_validator(mode="after")
    def _some(self) -> "ActivityIn":
        if not self.subject and not self.body.strip():
            raise ValueError("Vul een onderwerp of tekst in.")
        return self


class TimelineItem(BaseModel):
    type: str                 # note | call | email | meeting | invoice | credit_invoice | payment ...
    id: int
    occurred_at: datetime
    title: str
    body: str = ""
    amount: Decimal | None = None
    user_email: str | None = None
    link: str | None = None
    editable: bool = False


class BalanceSummary(BaseModel):
    receivable_open: Decimal = Decimal("0.00")
    receivable_overdue: Decimal = Decimal("0.00")
    payable_open: Decimal = Decimal("0.00")
    invoiced_this_year: Decimal = Decimal("0.00")


class TimelineOut(BaseModel):
    items: list[TimelineItem]
    balance: BalanceSummary


class ImportRowError(BaseModel):
    row: int
    message: str


class ImportResult(BaseModel):
    dry_run: bool
    created: int
    updated: int
    errors: list[ImportRowError]
