"""EU VAT ID check against the European Commission's VIES REST service."""
import logging
from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.core.errors import AppError
from app.core.validators import EU_COUNTRIES

log = logging.getLogger(__name__)


@dataclass
class ViesResult:
    valid: bool
    name: str | None
    address: str | None


def check_vat(vat_number: str) -> ViesResult:
    s = get_settings()
    if not s.vies_enabled:
        raise AppError(503, "vies_disabled", "De VIES-controle staat uit.")
    prefix, number = vat_number[:2], vat_number[2:]
    if prefix not in EU_COUNTRIES | {"EL", "XI"} or prefix == "GR":
        raise AppError(422, "vies_not_eu", "VIES controleert alleen btw-nummers uit de EU.")
    url = s.vies_url.format(country=prefix, number=number)
    try:
        r = httpx.get(url, timeout=10)
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("VIES check failed: %s", exc)
        raise AppError(502, "vies_unavailable", "De VIES-dienst is nu niet bereikbaar. Probeer het later opnieuw.")
    if data.get("userError") not in (None, "VALID", "INVALID"):
        raise AppError(502, "vies_unavailable", "De VIES-dienst gaf geen antwoord voor dit land. Probeer het later opnieuw.")

    def clean(v: object) -> str | None:
        return None if v in (None, "", "---") else str(v).strip()

    return ViesResult(valid=bool(data.get("isValid")), name=clean(data.get("name")), address=clean(data.get("address")))
