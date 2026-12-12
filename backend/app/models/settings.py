import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

DEFAULT_KOR_TEXT = "Vrijgesteld van omzetbelasting op grond van de kleineondernemersregeling (KOR)."


class LegalForm(str, enum.Enum):
    EENMANSZAAK = "eenmanszaak"   # incl. ZZP
    VOF = "vof"
    MAATSCHAP = "maatschap"
    BV = "bv"
    NV = "nv"
    STICHTING = "stichting"
    VERENIGING = "vereniging"
    ANDERS = "anders"


class CompanySettings(Base):
    """Single-row table (id = 1) with the company's own details."""

    __tablename__ = "company_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    legal_form: Mapped[LegalForm] = mapped_column(
        Enum(LegalForm, name="legal_form", values_callable=lambda e: [m.value for m in e]),
        default=LegalForm.EENMANSZAAK,
    )
    street: Mapped[str] = mapped_column(String(200), default="")
    postal_code: Mapped[str] = mapped_column(String(20), default="")
    city: Mapped[str] = mapped_column(String(100), default="")
    country: Mapped[str] = mapped_column(String(2), default="NL")
    kvk_number: Mapped[str] = mapped_column(String(8), default="")
    vat_number: Mapped[str] = mapped_column(String(20), default="")
    iban: Mapped[str] = mapped_column(String(34), default="")
    bic: Mapped[str] = mapped_column(String(11), default="")
    email: Mapped[str] = mapped_column(String(254), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    website: Mapped[str] = mapped_column(String(200), default="")
    logo_path: Mapped[str | None] = mapped_column(String(300))
    logo_mime: Mapped[str | None] = mapped_column(String(50))
    default_payment_term_days: Mapped[int] = mapped_column(Integer, default=30)
    invoice_number_format: Mapped[str] = mapped_column(String(50), default="{YYYY}-{0000}")
    credit_number_format: Mapped[str] = mapped_column(String(50), default="C{YYYY}-{0000}")
    kor_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    kor_text: Mapped[str] = mapped_column(Text, default=DEFAULT_KOR_TEXT)
    invoice_footer: Mapped[str] = mapped_column(Text, default="")
    terms_and_conditions: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class NumberSequence(Base):
    """Gap-free counters, e.g. ('invoice', 2026). Rows are locked FOR UPDATE when used."""

    __tablename__ = "number_sequences"

    scope: Mapped[str] = mapped_column(String(30), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, default=0)
