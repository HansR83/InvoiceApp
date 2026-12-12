from pydantic import BaseModel, ConfigDict, Field

from app.models.ledger import AccountType
from app.schemas.common import Str


class LedgerAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    account_type: AccountType
    rgs_code: str | None
    category: str
    system_role: str | None
    is_active: bool


class LedgerAccountCreate(BaseModel):
    code: Str = Field(min_length=1, max_length=10, pattern=r"^[0-9A-Za-z.\-]+$")
    name: Str = Field(min_length=1, max_length=150)
    account_type: AccountType
    rgs_code: Str | None = Field(default=None, max_length=30)
    category: Str = Field(default="", max_length=60)


class LedgerAccountUpdate(BaseModel):
    name: Str | None = Field(default=None, min_length=1, max_length=150)
    rgs_code: Str | None = Field(default=None, max_length=30)
    category: Str | None = Field(default=None, max_length=60)
    is_active: bool | None = None
