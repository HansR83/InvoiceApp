"""Validators for Dutch/EU identifiers. Each returns a normalized value or raises ValueError
with a Dutch message (Pydantic turns that into a field error)."""
import re

EU_COUNTRIES = {
    "AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IT",
    "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK",
}
# VAT ID prefixes differ from ISO codes for Greece (EL); Northern Ireland uses XI.
VAT_PREFIX_TO_COUNTRY = {"EL": "GR", "XI": "GB"}


def normalize_kvk(value: str) -> str:
    v = re.sub(r"\s", "", value or "")
    if v and not re.fullmatch(r"\d{8}", v):
        raise ValueError("Een KvK-nummer bestaat uit 8 cijfers.")
    return v


def normalize_vat_number(value: str) -> str:
    v = re.sub(r"[\s.\-]", "", value or "").upper()
    if not v:
        return v
    if not re.fullmatch(r"[A-Z]{2}[0-9A-Z+*]{2,13}", v):
        raise ValueError("Ongeldig btw-identificatienummer. Begin met de landcode, bijvoorbeeld NL123456789B01.")
    if v.startswith("NL") and not re.fullmatch(r"NL\d{9}B\d{2}", v):
        raise ValueError("Een Nederlands btw-id heeft de vorm NL123456789B01.")
    return v


def vat_country(vat_number: str) -> str | None:
    if len(vat_number) < 2:
        return None
    prefix = vat_number[:2]
    return VAT_PREFIX_TO_COUNTRY.get(prefix, prefix)


def normalize_iban(value: str) -> str:
    v = re.sub(r"\s", "", value or "").upper()
    if not v:
        return v
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", v):
        raise ValueError("Ongeldig IBAN.")
    rearranged = v[4:] + v[:4]
    digits = "".join(str(int(c, 36)) for c in rearranged)
    if int(digits) % 97 != 1:
        raise ValueError("Ongeldig IBAN (controlegetal klopt niet).")
    return v


def normalize_bic(value: str) -> str:
    v = re.sub(r"\s", "", value or "").upper()
    if v and not re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?", v):
        raise ValueError("Ongeldige BIC.")
    return v


def normalize_country(value: str) -> str:
    v = (value or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", v):
        raise ValueError("Gebruik een landcode van 2 letters, bijvoorbeeld NL.")
    return v


def normalize_postal_code(value: str, country: str = "NL") -> str:
    v = (value or "").strip().upper()
    if country == "NL" and v:
        compact = v.replace(" ", "")
        if not re.fullmatch(r"\d{4}[A-Z]{2}", compact):
            raise ValueError("Een Nederlandse postcode heeft de vorm 1234 AB.")
        return f"{compact[:4]} {compact[4:]}"
    return v


def is_eu(country: str) -> bool:
    return country.upper() in EU_COUNTRIES
