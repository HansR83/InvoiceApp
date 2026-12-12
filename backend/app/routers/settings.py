from datetime import date

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.db import get_db
from app.deps import AuthContext, require_admin, require_any
from app.schemas import MessageOut
from app.schemas.settings import CompanySettingsIn, CompanySettingsOut
from app.services import audit, storage
from app.services.company import get_company, missing_for_invoicing
from app.services.numbering import format_number, validate_format

router = APIRouter(prefix="/settings", tags=["settings"])

LOGO_TYPES = {"image/png", "image/jpeg", "image/webp"}


def _out(c) -> CompanySettingsOut:
    out = CompanySettingsOut.model_validate(c, from_attributes=True)
    out.has_logo = bool(c.logo_path)
    out.missing_for_invoicing = missing_for_invoicing(c)
    return out


@router.get("/company", response_model=CompanySettingsOut)
def read_company(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    c = get_company(db)
    db.commit()
    return _out(c)


@router.put("/company", response_model=CompanySettingsOut)
def update_company(data: CompanySettingsIn, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    c = get_company(db)
    before = audit.snapshot(c)
    values = data.model_dump()
    values["email"] = values["email"] or ""
    for k, v in values.items():
        setattr(c, k, v)
    db.flush()
    old, new = audit.diff(before, audit.snapshot(c))
    if new:
        audit.record(db, user_id=ctx.user.id, action="update", entity_type="company_settings", entity_id=1,
                     old=old, new=new, ip=ctx.ip)
    db.commit()
    return _out(c)


@router.get("/number-preview")
def number_preview(fmt: str = Query(max_length=50), _: AuthContext = Depends(require_any)):
    try:
        validate_format(fmt)
    except ValueError as e:
        raise AppError(422, "bad_format", str(e))
    year = date.today().year
    return {"examples": [format_number(fmt, year, n) for n in (1, 2, 125)]}


@router.post("/company/logo", response_model=CompanySettingsOut)
async def upload_logo(file: UploadFile = File(...), ctx: AuthContext = Depends(require_admin),
                      db: Session = Depends(get_db)):
    data = await file.read(2 * 1024 * 1024 + 1)
    mime = storage.validate_upload(data, LOGO_TYPES, max_bytes=2 * 1024 * 1024)
    c = get_company(db)
    old_path = c.logo_path
    c.logo_path = storage.save(data, "logo", mime)
    c.logo_mime = mime
    audit.record(db, user_id=ctx.user.id, action="update", entity_type="company_settings", entity_id=1,
                 old={"logo_path": old_path}, new={"logo_path": c.logo_path}, ip=ctx.ip, note="Logo geüpload")
    db.commit()
    # The old logo is not a financial record; finalized PDFs embed their own copy (phase 3).
    if old_path:
        storage.delete(old_path)
    return _out(c)


@router.get("/company/logo")
def get_logo(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    c = get_company(db)
    if not c.logo_path:
        raise not_found("Logo")
    return Response(storage.read(c.logo_path), media_type=c.logo_mime or "application/octet-stream",
                    headers={"Cache-Control": "private, max-age=300"})


@router.delete("/company/logo", response_model=MessageOut)
def delete_logo(ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    c = get_company(db)
    if c.logo_path:
        old = c.logo_path
        c.logo_path = None
        c.logo_mime = None
        audit.record(db, user_id=ctx.user.id, action="update", entity_type="company_settings", entity_id=1,
                     old={"logo_path": old}, new={"logo_path": None}, ip=ctx.ip, note="Logo verwijderd")
        db.commit()
        storage.delete(old)
    return MessageOut(message="Logo verwijderd.")
