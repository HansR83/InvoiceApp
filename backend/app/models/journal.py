import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.money import MoneyType
from app.db import Base
from app.models.sales import _enum


class Journal(str, enum.Enum):
    SALES = "sales"          # verkoopboek
    PURCHASE = "purchase"    # inkoopboek
    BANK = "bank"
    CASH = "cash"            # kas
    MEMORIAL = "memorial"    # memoriaal
    OPENING = "opening"      # beginbalans (phase 5)
    CLOSING = "closing"      # afsluiting (phase 5)


class JournalEntry(Base):
    """Journaalpost. Immutable once written (trigger); corrections are reversing entries.
    The database also checks, at commit, that debit equals credit for every entry."""

    __tablename__ = "journal_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(30), unique=True)   # e.g. MEM2026-0001, gap-free per journal and year
    journal: Mapped[Journal] = mapped_column(_enum(Journal, "journal"), index=True)
    entry_date: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str] = mapped_column(String(300), default="")
    source_type: Mapped[str | None] = mapped_column(String(30))     # sales_invoice | sales_payment | purchase_invoice | ...
    source_id: Mapped[int | None] = mapped_column(Integer)
    relation_id: Mapped[int | None] = mapped_column(ForeignKey("relations.id"), index=True)
    reverses_entry_id: Mapped[int | None] = mapped_column(ForeignKey("journal_entries.id"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    lines: Mapped[list["JournalLine"]] = relationship(back_populates="entry", order_by="JournalLine.id",
                                                      cascade="all, delete-orphan")


class JournalLine(Base):
    __tablename__ = "journal_lines"
    __table_args__ = (
        CheckConstraint("debit >= 0 AND credit >= 0 AND (debit = 0 OR credit = 0) AND debit + credit > 0",
                        name="one_side"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("journal_entries.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("ledger_accounts.id"), index=True)
    description: Mapped[str] = mapped_column(String(300), default="")
    debit: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    credit: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    vat_code: Mapped[str | None] = mapped_column(String(20))   # set on revenue/cost lines, for the VAT return (phase 5)
    relation_id: Mapped[int | None] = mapped_column(ForeignKey("relations.id"))

    entry: Mapped[JournalEntry] = relationship(back_populates="lines")
