"""CRM helpers: financial-record check, anonymization, GDPR export and CSV."""
import csv
import io
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models.crm import Address, AddressKind, ContactPerson, CustomerType, Relation, RelationActivity
from app.schemas.crm import AddressIn, ContactIn, ImportRowError, RelationIn
from app.services import audit

# Later phases register checks here (sales invoices, purchase invoices, payments, journal lines).
FINANCIAL_LINK_CHECKS: list[Callable[[Session, int], bool]] = []


def has_financial_records(db: Session, relation_id: int) -> bool:
    return any(check(db, relation_id) for check in FINANCIAL_LINK_CHECKS)


def billing_address(rel: Relation) -> Address | None:
    return next((a for a in rel.addresses if a.kind == AddressKind.BILLING), rel.addresses[0] if rel.addresses else None)


def apply(rel: Relation, data: RelationIn) -> None:
    values = data.model_dump(exclude={"addresses", "contacts"})
    for k in ("email", "invoice_email"):
        values[k] = values[k] or ""
    for k, v in values.items():
        setattr(rel, k, v)
    rel.addresses = [Address(**a.model_dump()) for a in data.addresses]
    rel.contacts = [ContactPerson(**{**c.model_dump(), "email": c.email or ""}) for c in data.contacts]


def full_snapshot(rel: Relation) -> dict[str, Any]:
    snap = audit.snapshot(rel)
    snap["addresses"] = [audit.snapshot(a, exclude={"relation_id"}) for a in rel.addresses]
    snap["contacts"] = [audit.snapshot(c, exclude={"relation_id"}) for c in rel.contacts]
    return snap


ANON_FIELDS = ("email", "invoice_email", "phone", "website", "iban", "bic", "notes", "kvk_number",
               "vies_name", "vies_address")


def anonymize(db: Session, rel: Relation) -> None:
    """Remove personal data but keep the record (and its id) for the books.

    Finalized invoices keep their own frozen copy of the customer's name and address, as the
    bewaarplicht requires; that copy is not changed here. For a business relation the VAT ID
    and country stay, because the ICP and VAT returns need them."""
    rel.name = f"Geanonimiseerde relatie #{rel.id}"
    rel.code = None
    for f in ANON_FIELDS:
        setattr(rel, f, None if f.startswith("vies_") else "")
    if rel.customer_type == CustomerType.PRIVATE or not rel.is_company:
        rel.vat_number = ""
    rel.tags = []
    rel.is_active = False
    rel.addresses = [Address(kind=a.kind, country=a.country) for a in rel.addresses]
    rel.contacts = []
    for act in db.scalars(select(RelationActivity).where(RelationActivity.relation_id == rel.id)):
        act.subject = "Geanonimiseerd"
        act.body = ""
    rel.anonymized_at = utcnow()


def gdpr_export(db: Session, rel: Relation) -> dict[str, Any]:
    acts = db.scalars(select(RelationActivity).where(RelationActivity.relation_id == rel.id)
                      .order_by(RelationActivity.occurred_at)).all()
    data = full_snapshot(rel)
    data["activities"] = [audit.snapshot(a, exclude={"relation_id"}) for a in acts]
    data["export_created_at"] = utcnow().isoformat()
    data["note"] = ("Export van alle persoonsgegevens over deze relatie (art. 15/20 AVG). "
                    "Facturen en betalingen worden vanaf fase 3 toegevoegd.")
    return data


# ---- CSV ------------------------------------------------------------------------
CSV_COLUMNS = ["code", "naam", "soort", "klant", "leverancier", "klanttype", "email", "factuur_email", "telefoon",
               "website", "kvk", "btw_nummer", "land", "betaaltermijn", "iban", "bic", "straat", "postcode", "plaats",
               "tags", "notities", "actief", "taal"]
TYPE_NL = {"nl": "nl", "eu_business": "eu_bedrijf", "non_eu": "buiten_eu", "private": "particulier"}
TYPE_FROM_NL = {v: k for k, v in TYPE_NL.items()} | {k: k for k in TYPE_NL}
YES = {"ja", "j", "yes", "y", "1", "true", "waar"}


def _yn(v: bool) -> str:
    return "ja" if v else "nee"


def to_csv(relations: list[Relation]) -> str:
    buf = io.StringIO()
    buf.write("﻿")  # BOM so Excel opens UTF-8 correctly
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(CSV_COLUMNS)
    for r in relations:
        a = billing_address(r)
        w.writerow([
            r.code or "", r.name, "bedrijf" if r.is_company else "persoon", _yn(r.is_customer), _yn(r.is_supplier),
            TYPE_NL[r.customer_type.value], r.email, r.invoice_email, r.phone, r.website, r.kvk_number, r.vat_number,
            r.country, "" if r.payment_term_days is None else r.payment_term_days, r.iban, r.bic,
            a.street if a else "", a.postal_code if a else "", a.city if a else "", ",".join(r.tags), r.notes,
            _yn(r.is_active), r.language,
        ])
    return buf.getvalue()


def _row_to_input(row: dict[str, str]) -> RelationIn:
    g = lambda k: (row.get(k) or "").strip()  # noqa: E731
    country = g("land").upper() or "NL"
    ctype = TYPE_FROM_NL.get(g("klanttype").lower())
    if g("klanttype") and ctype is None:
        raise ValueError(f"Onbekend klanttype '{g('klanttype')}'. Gebruik nl, eu_bedrijf, buiten_eu of particulier.")
    term = g("betaaltermijn")
    if g("taal") and g("taal").lower() not in ("nl", "en", "de"):
        raise ValueError(f"Onbekende taal '{g('taal')}'. Gebruik nl, en of de.")
    address = None
    if g("straat") or g("postcode") or g("plaats"):
        address = AddressIn(kind=AddressKind.BILLING, street=g("straat"), postal_code=g("postcode"), city=g("plaats"),
                            country=country)
    return RelationIn(
        code=g("code") or None, name=g("naam"), is_company=g("soort").lower() != "persoon",
        is_customer=g("klant").lower() in YES if g("klant") else True,
        is_supplier=g("leverancier").lower() in YES,
        customer_type=CustomerType(ctype) if ctype else CustomerType.NL,
        email=g("email") or None, invoice_email=g("factuur_email") or None, phone=g("telefoon"), website=g("website"),
        kvk_number=g("kvk"), vat_number=g("btw_nummer"), country=country,
        payment_term_days=int(term) if term else None, iban=g("iban"), bic=g("bic"),
        tags=[t for t in g("tags").split(",") if t.strip()], notes=g("notities"),
        is_active=g("actief").lower() in YES if g("actief") else True,
        language=g("taal").lower() or "nl",  # type: ignore[arg-type]
        addresses=[address] if address else [], contacts=[],
    )


def _message(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        parts = []
        for e in exc.errors():
            field = ".".join(str(p) for p in e.get("loc", ()))
            msg = str(e.get("msg", "")).removeprefix("Value error, ")
            parts.append(f"{field}: {msg}" if field else msg)
        return "; ".join(parts)
    return str(exc)


def parse_csv(text: str) -> tuple[list[tuple[int, RelationIn]], list[ImportRowError]]:
    text = text.lstrip("﻿")
    sample = text[:2000]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames or "naam" not in [f.strip().lower() for f in reader.fieldnames]:
        return [], [ImportRowError(row=1, message="De kolom 'naam' ontbreekt. Gebruik de kolommen van de export.")]
    reader.fieldnames = [f.strip().lower() for f in reader.fieldnames]
    rows, errors = [], []
    for i, row in enumerate(reader, start=2):
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue
        try:
            rows.append((i, _row_to_input(row)))
        except (ValidationError, ValueError) as exc:
            errors.append(ImportRowError(row=i, message=_message(exc)))
    return rows, errors
