import enum
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.money import MoneyType
from app.db import Base
from app.models.items import QtyType


def _enum(e: type[enum.Enum], name: str) -> Enum:
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x])


class InvoiceKind(str, enum.Enum):
    INVOICE = "invoice"
    CREDIT = "credit"


class InvoiceStatus(str, enum.Enum):
    CONCEPT = "concept"
    FINAL = "final"                      # definitief
    SENT = "sent"                        # verzonden
    PARTIALLY_PAID = "partially_paid"    # deels betaald
    PAID = "paid"                        # betaald
    CREDITED = "credited"                # gecrediteerd


class PaymentMethod(str, enum.Enum):
    BANK = "bank"
    CASH = "cash"
    CARD = "card"
    OTHER = "other"


class InvoiceTemplate(Base):
    __tablename__ = "invoice_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    primary_color: Mapped[str] = mapped_column(String(7), default="#1f4e8c")
    font_family: Mapped[str] = mapped_column(String(60), default="Helvetica")
    show_logo: Mapped[bool] = mapped_column(Boolean, default=True)
    header_text: Mapped[str] = mapped_column(Text, default="")
    footer_text: Mapped[str] = mapped_column(Text, default="")
    # Optional fields: show_sku, show_unit, show_discount, show_reference, show_supply_date, show_terms
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class SalesInvoice(Base):
    __tablename__ = "sales_invoices"
    __table_args__ = (UniqueConstraint("number", name="uq_sales_invoices_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[InvoiceKind] = mapped_column(_enum(InvoiceKind, "invoice_kind"), default=InvoiceKind.INVOICE)
    status: Mapped[InvoiceStatus] = mapped_column(_enum(InvoiceStatus, "invoice_status"), default=InvoiceStatus.CONCEPT, index=True)
    number: Mapped[str | None] = mapped_column(String(50))
    sequence_year: Mapped[int | None] = mapped_column(Integer)
    sequence_value: Mapped[int | None] = mapped_column(Integer)
    relation_id: Mapped[int] = mapped_column(ForeignKey("relations.id"), index=True)
    invoice_date: Mapped[date] = mapped_column(Date)
    supply_date: Mapped[date | None] = mapped_column(Date)
    payment_term_days: Mapped[int] = mapped_column(Integer, default=30)
    due_date: Mapped[date] = mapped_column(Date)
    reference: Mapped[str] = mapped_column(String(200), default="")      # customer's reference / PO
    intro_text: Mapped[str] = mapped_column(Text, default="")
    footer_text: Mapped[str] = mapped_column(Text, default="")
    template_id: Mapped[int | None] = mapped_column(ForeignKey("invoice_templates.id"))
    credited_invoice_id: Mapped[int | None] = mapped_column(ForeignKey("sales_invoices.id"))
    kor_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    total_net: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    total_vat: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    total_gross: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    amount_paid: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    # For an invoice: total of finalized credit notes against it (positive).
    amount_credited: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    # Frozen at finalization: seller and buyer details, VAT texts, per-rate totals.
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    pdf_document_id: Mapped[int | None] = mapped_column(ForeignKey("stored_documents.id"))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    lines: Mapped[list["SalesInvoiceLine"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="SalesInvoiceLine.position")

    @property
    def open_amount(self) -> Decimal:
        return self.total_gross - self.amount_paid - self.amount_credited

    @property
    def is_final(self) -> bool:
        return self.status != InvoiceStatus.CONCEPT


class SalesInvoiceLine(Base):
    __tablename__ = "sales_invoice_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("sales_invoices.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"))
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(QtyType)
    unit: Mapped[str] = mapped_column(String(20), default="stuk")
    unit_price: Mapped[Decimal] = mapped_column(MoneyType)
    discount_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    vat_code: Mapped[str] = mapped_column(String(20))
    vat_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    revenue_account_id: Mapped[int | None] = mapped_column(ForeignKey("ledger_accounts.id"))
    net_amount: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    vat_amount: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))

    invoice: Mapped[SalesInvoice] = relationship(back_populates="lines")


class SalesPayment(Base):
    """Payments are never edited or deleted; a mistake is corrected with a reversal (negative amount)."""

    __tablename__ = "sales_payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("sales_invoices.id"), index=True)
    payment_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(MoneyType)
    method: Mapped[PaymentMethod] = mapped_column(_enum(PaymentMethod, "payment_method"))
    reference: Mapped[str] = mapped_column(String(200), default="")
    reverses_payment_id: Mapped[int | None] = mapped_column(ForeignKey("sales_payments.id"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReminderTemplate(Base):
    __tablename__ = "reminder_templates"

    level: Mapped[int] = mapped_column(Integer, primary_key=True)   # 1, 2, 3 (= aanmaning)
    name: Mapped[str] = mapped_column(String(100))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    days_after_due: Mapped[int] = mapped_column(Integer, default=7)


class InvoiceReminder(Base):
    __tablename__ = "invoice_reminders"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("sales_invoices.id"), index=True)
    level: Mapped[int] = mapped_column(Integer)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    emailed_to: Mapped[str | None] = mapped_column(String(254))
    document_id: Mapped[int | None] = mapped_column(ForeignKey("stored_documents.id"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
