from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.validators import normalize_postal_code
from app.models.settings import LegalForm
from app.schemas.common import Bic, Country, Iban, Kvk, Str, VatNumber
from app.services.numbering import validate_format


class CompanySettingsIn(BaseModel):
    name: Str = Field(min_length=1, max_length=200)
    legal_form: LegalForm
    street: Str = Field(default="", max_length=200)
    postal_code: Str = Field(default="", max_length=20)
    city: Str = Field(default="", max_length=100)
    country: Country = "NL"
    kvk_number: Kvk = ""
    vat_number: VatNumber = ""
    iban: Iban = ""
    bic: Bic = ""
    email: EmailStr | None = None
    phone: Str = Field(default="", max_length=40)
    website: Str = Field(default="", max_length=200)
    default_payment_term_days: int = Field(default=30, ge=0, le=365)
    invoice_number_format: Str = "{YYYY}-{0000}"
    credit_number_format: Str = "C{YYYY}-{0000}"
    kor_enabled: bool = False
    kor_text: Str = Field(default="", max_length=1000)
    invoice_footer: str = Field(default="", max_length=2000)
    terms_and_conditions: str = Field(default="", max_length=20000)

    @field_validator("invoice_number_format", "credit_number_format")
    @classmethod
    def _fmt(cls, value: str) -> str:
        return validate_format(value)

    @model_validator(mode="after")
    def _postal(self) -> "CompanySettingsIn":
        self.postal_code = normalize_postal_code(self.postal_code, self.country)
        if self.invoice_number_format == self.credit_number_format:
            raise ValueError("Factuur- en creditnummers moeten een verschillend formaat hebben.")
        return self


class CompanySettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    legal_form: LegalForm
    street: str
    postal_code: str
    city: str
    country: str
    kvk_number: str
    vat_number: str
    iban: str
    bic: str
    email: str
    phone: str
    website: str
    has_logo: bool = False
    default_payment_term_days: int
    invoice_number_format: str
    credit_number_format: str
    kor_enabled: bool
    kor_text: str
    invoice_footer: str
    terms_and_conditions: str
    updated_at: datetime | None
    missing_for_invoicing: list[str] = []
