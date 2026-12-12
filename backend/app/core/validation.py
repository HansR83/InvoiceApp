"""Translate Pydantic validation errors into Dutch messages for the UI."""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

MESSAGES = {
    "missing": "Dit veld is verplicht.",
    "string_too_short": "Deze waarde is te kort.",
    "string_too_long": "Deze waarde is te lang.",
    "value_error": "Ongeldige waarde.",
    "int_parsing": "Voer een geheel getal in.",
    "decimal_parsing": "Voer een geldig bedrag in.",
    "date_from_datetime_parsing": "Voer een geldige datum in.",
    "date_parsing": "Voer een geldige datum in.",
    "enum": "Kies een geldige optie.",
    "greater_than_equal": "Deze waarde is te laag.",
    "less_than_equal": "Deze waarde is te hoog.",
    "bool_parsing": "Ongeldige ja/nee-waarde.",
}


async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")]
        msg = MESSAGES.get(err.get("type", ""), "Ongeldige waarde.")
        if "email" in str(err.get("msg", "")).lower():
            msg = "Voer een geldig e-mailadres in."
        fields.append({"field": ".".join(loc), "message": msg})
    return JSONResponse(
        status_code=422,
        content={"detail": {"code": "validation_error", "message": "Controleer de ingevulde velden.", "fields": fields}},
    )
