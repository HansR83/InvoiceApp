from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.journal import Journal
from app.schemas.common import Str


class JournalLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    account_id: int
    account_code: str = ""
    account_name: str = ""
    description: str
    debit: Decimal
    credit: Decimal
    vat_code: str | None
    relation_id: int | None


class JournalEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    journal: Journal
    entry_date: date
    description: str
    source_type: str | None
    source_id: int | None
    source_link: str | None = None
    relation_id: int | None
    relation_name: str | None = None
    reverses_entry_id: int | None
    reversed_by_id: int | None = None
    created_at: datetime
    total: Decimal = Decimal("0.00")
    lines: list[JournalLineOut] = []


class MemorialLineIn(BaseModel):
    account_id: int
    description: Str = Field(default="", max_length=300)
    debit: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    credit: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    relation_id: int | None = None

    @model_validator(mode="after")
    def _one_side(self) -> "MemorialLineIn":
        if (self.debit > 0) == (self.credit > 0):
            raise ValueError("Vul per regel óf debet óf credit in.")
        return self


class MemorialIn(BaseModel):
    entry_date: date
    description: Str = Field(min_length=1, max_length=300)
    lines: list[MemorialLineIn] = Field(min_length=2, max_length=100)


class ReverseIn(BaseModel):
    reason: Str = Field(min_length=3, max_length=200)
    entry_date: date | None = None
