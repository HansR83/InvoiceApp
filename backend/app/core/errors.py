from fastapi import HTTPException


class AppError(HTTPException):
    """Error with a stable machine code and a Dutch, user-facing message."""

    def __init__(self, status_code: int, code: str, message: str, extra: dict | None = None):
        detail = {"code": code, "message": message}
        if extra:
            detail.update(extra)
        super().__init__(status_code=status_code, detail=detail)


def not_found(entity: str = "Item") -> AppError:
    return AppError(404, "not_found", f"{entity} niet gevonden.")


def forbidden() -> AppError:
    return AppError(403, "forbidden", "U heeft geen rechten voor deze actie.")
