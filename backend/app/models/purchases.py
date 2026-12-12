import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.money import MoneyType
from app.db import Base
from app.models.items import QtyType
from app.models.sales import PaymentMethod, _enum


class PurchaseStatus(str, enum.Enum):
    CONCEPT = "concept"
    OPEN = "open"                        # geboekt, nog niet betaald
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"


class PurchaseInvoice(Base):
    """Inkoopfactuur. Editable as concept; booking makes it immutable (trigger) and writes the journal entry."""

    __tablename__ = "purchase_invoices"
    __table_args__ = (UniqueConstraint("relation_id", "supplier_invoice_number", name="uq_purchase_supplier_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[PurchaseStatus] = mapped_column(_enum(PurchaseStatus, "purchase_status"), default=PurchaseStatus.CONCEPT)
    relation_id: Mapped[int] = mapped_column(ForeignKey("relations.id"), index=True)
    supplier_invoice_number: Mapped[str] = mapped_column(String(60))
    invoice_date: Mapped[date] = mapped_column(Date, index=True)
    due_date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(300), default="")
    total_net: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    total_vat: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))        # VAT charged by the supplier
    total_reverse_vat: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))  # self-assessed (verlegd)
    total_gross: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))      # what we owe the supplier
    amount_paid: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    document_id: Mapped[int | None] = mapped_column(ForeignKey("stored_documents.id"))
    booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    lines: Mapped[list["PurchaseInvoiceLine"]] = relationship(back_populates="invoice", order_by="PurchaseInvoiceLine.position",
                                                              cascade="all, delete-orphan")

    @property
    def is_booked(self) -> bool:
        return self.status != PurchaseStatus.CONCEPT

    @property
    def open_amount(self) -> Decimal:
        return self.total_gross - self.amount_paid


class PurchaseInvoiceLine(Base):
    __tablename__ = "purchase_invoice_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("purchase_invoices.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[str] = mapped_column(Text, default="")
    net_amount: Mapped[Decimal] = mapped_column(MoneyType)
    vat_code: Mapped[str] = mapped_column(String(20))
    reverse_rate_code: Mapped[str | None] = mapped_column(String(20))   # HOOG/LAAG used to self-assess reverse-charge VAT
    vat_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"))
    vat_amount: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    vat_override: Mapped[bool] = mapped_column(default=False)          # VAT amount taken from the supplier's invoice
    account_id: Mapped[int] = mapped_column(ForeignKey("ledger_accounts.id"))
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"))
    quantity: Mapped[Decimal | None] = mapped_column(QtyType)          # only for stock items

    invoice: Mapped[PurchaseInvoice] = relationship(back_populates="lines")


class PurchasePayment(Base):
    """Never edited or deleted; a mistake is corrected with a reversal (negative amount)."""

    __tablename__ = "purchase_payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("purchase_invoices.id"), index=True)
    payment_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(MoneyType)
    method: Mapped[PaymentMethod] = mapped_column(_enum(PaymentMethod, "payment_method"))
    reference: Mapped[str] = mapped_column(String(200), default="")
    reverses_payment_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_payments.id"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
