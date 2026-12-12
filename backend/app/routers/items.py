from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.db import get_db
from app.deps import FINANCE_WRITE, AuthContext, require_any, require_roles
from app.models.items import Item, StockMovement, StockMovementKind
from app.models.ledger import AccountType, LedgerAccount
from app.models.user import Role
from app.models.vat import VatRate
from app.schemas import Page
from app.schemas.items import ItemIn, ItemOut, StockCorrectionIn, StockMovementOut
from app.services import audit

router = APIRouter(prefix="/items", tags=["items"])
require_item_write = require_roles(Role.ADMIN, Role.BOEKHOUDER, Role.MEDEWERKER)


def _out(item: Item) -> ItemOut:
    o = ItemOut.model_validate(item, from_attributes=True)
    o.low_stock = bool(item.track_stock and item.low_stock_threshold is not None
                       and item.stock_quantity <= item.low_stock_threshold)
    return o


def _validate(db: Session, data: ItemIn, exclude_id: int | None = None) -> None:
    stmt = select(Item.id).where(Item.sku == data.sku)
    if exclude_id:
        stmt = stmt.where(Item.id != exclude_id)
    if db.scalar(stmt):
        raise AppError(409, "sku_taken", f"Artikelcode {data.sku} bestaat al.")
    if not db.scalar(select(VatRate.id).where(VatRate.code == data.vat_code)):
        raise AppError(422, "unknown_vat", f"Onbekende btw-code {data.vat_code}.")
    if data.revenue_account_id:
        acc = db.get(LedgerAccount, data.revenue_account_id)
        if not acc or acc.account_type != AccountType.REVENUE:
            raise AppError(422, "bad_account", "Kies een omzetrekening.")


@router.get("", response_model=Page[ItemOut])
def list_items(_: AuthContext = Depends(require_any), db: Session = Depends(get_db),
               q: str | None = Query(None, max_length=100), active: bool | None = True,
               low_stock: bool = False, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    stmt = select(Item)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Item.sku.ilike(like), Item.name.ilike(like), Item.description.ilike(like)))
    if active is not None:
        stmt = stmt.where(Item.is_active.is_(active))
    if low_stock:
        stmt = stmt.where(Item.track_stock.is_(True), Item.low_stock_threshold.is_not(None),
                          Item.stock_quantity <= Item.low_stock_threshold)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Item.sku).offset((page - 1) * page_size).limit(page_size)).all()
    return Page[ItemOut](items=[_out(i) for i in rows], total=total, page=page, page_size=page_size)


@router.get("/search", response_model=list[ItemOut])
def search(q: str = Query("", max_length=100), _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    """Autocomplete for invoice lines: active items whose code or name matches; code prefix first."""
    like = f"%{q.strip()}%"
    rows = db.scalars(select(Item).where(Item.is_active.is_(True), or_(Item.sku.ilike(like), Item.name.ilike(like)))
                      .order_by(Item.sku.ilike(f"{q.strip()}%").desc(), Item.name).limit(10)).all()
    return [_out(i) for i in rows]


@router.post("", response_model=ItemOut, status_code=201)
def create_item(data: ItemIn, ctx: AuthContext = Depends(require_item_write), db: Session = Depends(get_db)):
    _validate(db, data)
    item = Item(**data.model_dump(), stock_quantity=0)
    db.add(item)
    db.flush()
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="item", entity_id=item.id,
                 new=audit.snapshot(item), ip=ctx.ip)
    db.commit()
    return _out(item)


@router.get("/{item_id}", response_model=ItemOut)
def get_item(item_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise not_found("Artikel")
    return _out(item)


@router.put("/{item_id}", response_model=ItemOut)
def update_item(item_id: int, data: ItemIn, ctx: AuthContext = Depends(require_item_write), db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise not_found("Artikel")
    _validate(db, data, exclude_id=item.id)
    before = audit.snapshot(item)
    for k, v in data.model_dump().items():
        setattr(item, k, v)
    db.flush()
    old, new = audit.diff(before, audit.snapshot(item))
    if new:
        audit.record(db, user_id=ctx.user.id, action="update", entity_type="item", entity_id=item.id,
                     old=old, new=new, ip=ctx.ip)
    db.commit()
    return _out(item)


@router.get("/{item_id}/stock", response_model=list[StockMovementOut])
def stock_movements(item_id: int, _: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return db.scalars(select(StockMovement).where(StockMovement.item_id == item_id)
                      .order_by(StockMovement.movement_date.desc(), StockMovement.id.desc()).limit(500)).all()


@router.post("/{item_id}/stock", response_model=ItemOut)
def correct_stock(item_id: int, data: StockCorrectionIn, ctx: AuthContext = Depends(require_roles(*FINANCE_WRITE)),
                  db: Session = Depends(get_db)):
    item = db.get(Item, item_id, with_for_update=True)
    if not item:
        raise not_found("Artikel")
    if not item.track_stock:
        raise AppError(409, "no_stock", "Voorraadbeheer staat uit voor dit artikel.")
    if data.quantity == 0:
        raise AppError(422, "zero_quantity", "Het aantal mag niet 0 zijn.")
    db.add(StockMovement(item_id=item.id, movement_date=data.movement_date or date.today(), quantity=data.quantity,
                         kind=StockMovementKind.CORRECTION, reason=data.reason, user_id=ctx.user.id))
    before = item.stock_quantity
    item.stock_quantity += data.quantity
    audit.record(db, user_id=ctx.user.id, action="stock_correction", entity_type="item", entity_id=item.id,
                 old={"stock_quantity": str(before)}, new={"stock_quantity": str(item.stock_quantity)},
                 ip=ctx.ip, note=data.reason)
    db.commit()
    return _out(item)
