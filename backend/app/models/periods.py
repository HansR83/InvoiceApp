import enum
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.sales import _enum


class YearStatus(str, enum.Enum):
    OPEN = "open"
    CLOSED = "closed"


class VatFrequency(str, enum.Enum):
    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


class VatPeriodStatus(str, enum.Enum):
    OPEN = "open"
    FILED = "filed"     # aangifte gedaan (manually marked); locks VAT bookings in the period


class BookYear(Base):
    """Boekjaar. A closed year is locked: no bookings with a date inside it are accepted."""

    __tablename__ = "book_years"
    __table_args__ = (CheckConstraint("end_date >= start_date", name="dates"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    start_date: Mapped[date] = mapped_column(Date, unique=True)
    end_date: Mapped[date] = mapped_column(Date, unique=True)
    status: Mapped[YearStatus] = mapped_column(_enum(YearStatus, "year_status"), default=YearStatus.OPEN)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    closing_entry_id: Mapped[int | None] = mapped_column(ForeignKey("journal_entries.id"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def contains(self, d: date) -> bool:
        return self.start_date <= d <= self.end_date


class VatPeriod(Base):
    """Btw-tijdvak (month, quarter or year). Marking it filed locks bookings with VAT in it and
    moves the VAT balances of the period to the settlement account (Afdracht omzetbelasting)."""

    __tablename__ = "vat_periods"
    __table_args__ = (CheckConstraint("end_date >= start_date", name="dates"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    start_date: Mapped[date] = mapped_column(Date, unique=True)
    end_date: Mapped[date] = mapped_column(Date, unique=True)
    frequency: Mapped[VatFrequency] = mapped_column(_enum(VatFrequency, "vat_frequency"))
    status: Mapped[VatPeriodStatus] = mapped_column(_enum(VatPeriodStatus, "vat_period_status"), default=VatPeriodStatus.OPEN)
    filed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    filed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    settlement_entry_id: Mapped[int | None] = mapped_column(ForeignKey("journal_entries.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def label(self) -> str:
        if self.frequency == VatFrequency.MONTH:
            months = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
                      "oktober", "november", "december"]
            return f"{months[self.start_date.month - 1]} {self.start_date.year}"
        if self.frequency == VatFrequency.QUARTER:
            return f"{(self.start_date.month - 1) // 3 + 1}e kwartaal {self.start_date.year}"
        return f"jaar {self.start_date.year}"
