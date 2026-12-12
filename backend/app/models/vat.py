import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, Enum, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class VatKind(str, enum.Enum):
    STANDARD = "standard"          # normal Dutch VAT (21%, 9%)
    ZERO = "zero"                  # 0% domestic
    EXEMPT = "exempt"              # vrijgesteld (art. 11 Wet OB)
    REVERSE_NL = "reverse_nl"      # btw verlegd, binnenland
    ICP = "icp"                    # intracommunautaire levering/dienst
    EXPORT = "export"              # buiten de EU


class VatRate(Base):
    """VAT codes with validity periods. Percentages are never hard-coded in the app:
    a law change means adding a new row with a new valid_from."""

    __tablename__ = "vat_rates"
    __table_args__ = (UniqueConstraint("code", "valid_from", name="uq_vat_rates_code_valid_from"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), index=True)
    description: Mapped[str] = mapped_column(String(200))
    kind: Mapped[VatKind] = mapped_column(Enum(VatKind, name="vat_kind", values_callable=lambda e: [m.value for m in e]))
    percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    # Rubriek on the VAT return for sales (1a, 1b, 1e, 3a, 3b) and for purchases (2a, 4a, 4b), if any.
    sales_rubriek: Mapped[str | None] = mapped_column(String(4))
    purchase_rubriek: Mapped[str | None] = mapped_column(String(4))
    # Mandatory text on the invoice, e.g. "Btw verlegd".
    invoice_text: Mapped[str | None] = mapped_column(String(300))
    requires_customer_vat_id: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
