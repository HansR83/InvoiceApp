from typing import Annotated

from pydantic import AfterValidator, BeforeValidator

from app.core import validators as v


def _strip(x: object) -> object:
    return x.strip() if isinstance(x, str) else x


Str = Annotated[str, BeforeValidator(_strip)]
Kvk = Annotated[str, BeforeValidator(_strip), AfterValidator(v.normalize_kvk)]
VatNumber = Annotated[str, BeforeValidator(_strip), AfterValidator(v.normalize_vat_number)]
Iban = Annotated[str, BeforeValidator(_strip), AfterValidator(v.normalize_iban)]
Bic = Annotated[str, BeforeValidator(_strip), AfterValidator(v.normalize_bic)]
Country = Annotated[str, BeforeValidator(_strip), AfterValidator(v.normalize_country)]
