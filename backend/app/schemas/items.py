from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.items import StockMovementKind
from app.schemas.common import Str


class ItemIn(BaseModel):
    sku: Str = Field(min_length=1, max_length=40)
    name: Str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    unit: Str = Field(default="stuk", min_length=1, max_length=20)
    sales_price: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    purchase_price: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    vat_code: Str = Field(default="HOOG", max_length=20)
    revenue_account_id: int | None = None
    is_active: bool = True
    track_stock: bool = False
    low_stock_threshold: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=3)


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sku: str
    name: str
    description: str
    unit: str
    sales_price: Decimal
    purchase_price: Decimal
    vat_code: str
    revenue_account_id: int | None
    is_active: bool
    track_stock: bool
    stock_quantity: Decimal
    low_stock_threshold: Decimal | None
    low_stock: bool = False
    updated_at: datetime


class StockCorrectionIn(BaseModel):
    quantity: Decimal = Field(max_digits=14, decimal_places=3)   # + or -
    reason: Str = Field(min_length=3, max_length=300)
    movement_date: date | None = None


class StockMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    movement_date: date
    quantity: Decimal
    kind: StockMovementKind
    reason: str
    source_type: str | None
    source_id: int | None
    created_at: datetime
