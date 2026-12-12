from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.vat import VatRate
from app.services.vat_engine import RateInfo


def rate_on(db: Session, code: str, on: date) -> VatRate:
    rate = db.scalar(
        select(VatRate).where(
            VatRate.code == code, VatRate.is_active.is_(True), VatRate.valid_from <= on,
            or_(VatRate.valid_to.is_(None), VatRate.valid_to >= on),
        )
    )
    if rate is None:
        raise AppError(422, "vat_rate_missing", f"Geen geldig btw-tarief '{code}' op {on:%d-%m-%Y}.")
    return rate


def rates_on(db: Session, on: date) -> list[VatRate]:
    return list(db.scalars(
        select(VatRate).where(
            VatRate.is_active.is_(True), VatRate.valid_from <= on,
            or_(VatRate.valid_to.is_(None), VatRate.valid_to >= on),
        ).order_by(VatRate.id)
    ))


def to_info(rate: VatRate) -> RateInfo:
    return RateInfo(code=rate.code, kind=rate.kind, percentage=rate.percentage, sales_rubriek=rate.sales_rubriek,
                    invoice_text=rate.invoice_text, requires_customer_vat_id=rate.requires_customer_vat_id)


def check_no_overlap(db: Session, code: str, valid_from: date, valid_to: date | None, exclude_id: int | None = None) -> None:
    stmt = select(VatRate).where(VatRate.code == code)
    if exclude_id:
        stmt = stmt.where(VatRate.id != exclude_id)
    for other in db.scalars(stmt):
        a_end = valid_to or date.max
        b_end = other.valid_to or date.max
        if valid_from <= b_end and other.valid_from <= a_end:
            raise AppError(409, "vat_overlap",
                           f"De geldigheid overlapt met tarief {other.code} {other.percentage}% "
                           f"vanaf {other.valid_from:%d-%m-%Y}. Zet eerst een einddatum op het oude tarief.")
