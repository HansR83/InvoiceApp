from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.db import get_db
from app.deps import FINANCE_WRITE, AuthContext, require_any, require_roles
from app.models.ledger import LedgerAccount
from app.schemas.ledger import LedgerAccountCreate, LedgerAccountOut, LedgerAccountUpdate
from app.services import audit

router = APIRouter(prefix="/ledger-accounts", tags=["ledger"])


@router.get("", response_model=list[LedgerAccountOut])
def list_accounts(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return db.scalars(select(LedgerAccount).order_by(LedgerAccount.code)).all()


@router.post("", response_model=LedgerAccountOut, status_code=201)
def create_account(data: LedgerAccountCreate, ctx: AuthContext = Depends(require_roles(*FINANCE_WRITE)),
                   db: Session = Depends(get_db)):
    if db.scalar(select(LedgerAccount.id).where(LedgerAccount.code == data.code)):
        raise AppError(409, "code_taken", f"Rekeningnummer {data.code} bestaat al.")
    acc = LedgerAccount(**data.model_dump(), is_active=True)
    db.add(acc)
    db.flush()
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="ledger_account", entity_id=acc.id,
                 new=audit.snapshot(acc), ip=ctx.ip)
    db.commit()
    return acc


@router.patch("/{account_id}", response_model=LedgerAccountOut)
def update_account(account_id: int, data: LedgerAccountUpdate,
                   ctx: AuthContext = Depends(require_roles(*FINANCE_WRITE)), db: Session = Depends(get_db)):
    """Only name, RGS reference, category and active flag can change; code and type are fixed."""
    acc = db.get(LedgerAccount, account_id)
    if not acc:
        raise not_found("Grootboekrekening")
    changes = data.model_dump(exclude_unset=True)
    if changes.get("is_active") is False and acc.system_role:
        raise AppError(409, "system_account", "Deze rekening wordt door de boekhouding zelf gebruikt en kan niet inactief worden.")
    before = audit.snapshot(acc)
    for k, v in changes.items():
        if v is not None or k == "rgs_code":
            setattr(acc, k, v)
    db.flush()
    old, new = audit.diff(before, audit.snapshot(acc))
    if new:
        audit.record(db, user_id=ctx.user.id, action="update", entity_type="ledger_account", entity_id=acc.id,
                     old=old, new=new, ip=ctx.ip)
    db.commit()
    return acc
