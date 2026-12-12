from sqlalchemy.orm import Session

from app.models.settings import CompanySettings


def get_company(db: Session) -> CompanySettings:
    row = db.get(CompanySettings, 1)
    if row is None:
        row = CompanySettings(id=1)
        db.add(row)
        db.flush()
    return row


def missing_for_invoicing(c: CompanySettings) -> list[str]:
    """Company fields an invoice legally needs (art. 35a Wet OB + Handelsregisterbesluit)."""
    checks = {
        "Bedrijfsnaam": c.name,
        "Adres": c.street,
        "Postcode": c.postal_code,
        "Plaats": c.city,
        "KvK-nummer": c.kvk_number,
        "Btw-identificatienummer": c.vat_number,
        "IBAN": c.iban,
    }
    return [label for label, value in checks.items() if not value]
