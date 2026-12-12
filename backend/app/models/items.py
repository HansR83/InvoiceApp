import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.money import MoneyType
from app.db import Base

QtyType = Numeric(14, 3)


class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    unit: Mapped[str] = mapped_column(String(20), default="stuk")
    sales_price: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    purchase_price: Mapped[Decimal] = mapped_column(MoneyType, default=Decimal("0.00"))
    vat_code: Mapped[str] = mapped_column(String(20), default="HOOG")
    revenue_account_id: Mapped[int | None] = mapped_column(ForeignKey("ledger_accounts.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    track_stock: Mapped[bool] = mapped_column(Boolean, default=False)
    stock_quantity: Mapped[Decimal] = mapped_column(QtyType, default=Decimal("0"))
    low_stock_threshold: Mapped[Decimal | None] = mapped_column(QtyType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class StockMovementKind(str, enum.Enum):
    SALE = "sale"              # out, from a finalized sales invoice
    SALE_CREDIT = "sale_credit"  # back in, from a credit invoice
    PURCHASE = "purchase"      # in, from a purchase invoice (phase 4)
    CORRECTION = "correction"  # manual, with a reason


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    movement_date: Mapped[date] = mapped_column(Date)
    quantity: Mapped[Decimal] = mapped_column(QtyType)  # + in, - out
    kind: Mapped[StockMovementKind] = mapped_column(
        Enum(StockMovementKind, name="stock_movement_kind", values_callable=lambda e: [m.value for m in e]))
    reason: Mapped[str] = mapped_column(String(300), default="")
    source_type: Mapped[str | None] = mapped_column(String(30))
    source_id: Mapped[int | None] = mapped_column()
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
