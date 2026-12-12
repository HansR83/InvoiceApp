import enum

from sqlalchemy import Boolean, Enum, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AccountType(str, enum.Enum):
    ASSET = "asset"          # activa
    LIABILITY = "liability"  # passiva (schulden)
    EQUITY = "equity"        # eigen vermogen
    REVENUE = "revenue"      # opbrengsten
    EXPENSE = "expense"      # kosten

    @property
    def is_balance_sheet(self) -> bool:
        return self in (AccountType.ASSET, AccountType.LIABILITY, AccountType.EQUITY)


class LedgerAccount(Base):
    """Grootboekrekening. Accounts with a system_role are used by the booking engine."""

    __tablename__ = "ledger_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(150))
    account_type: Mapped[AccountType] = mapped_column(
        Enum(AccountType, name="account_type", values_callable=lambda e: [m.value for m in e])
    )
    rgs_code: Mapped[str | None] = mapped_column(String(30))
    category: Mapped[str] = mapped_column(String(60), default="")
    system_role: Mapped[str | None] = mapped_column(String(40), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
