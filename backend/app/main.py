import logging

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.validation import validation_handler
from app.db import get_db
from app.deps import require_admin
import app.services.journal_hooks  # noqa: F401  (books sales/purchase documents and payments)
import app.services.periods  # noqa: F401  (period locks for book years and VAT periods)
import app.services.sales_hooks  # noqa: F401  (registers CRM timeline/balance providers)
import app.services.purchase_hooks  # noqa: F401  (registers CRM timeline/balance providers)
from app.routers import periods as periods_router
from app.routers import (
    audit_log, auth, invoices, items, journal, ledger, purchases, relations, reports, settings, templates, users, vat,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

DISCLAIMER = (
    "Deze applicatie ondersteunt uw boekhouding maar is geen fiscaal advies. "
    "Controleer btw-tarieven en -regels altijd bij de Belastingdienst."
)


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(
        title="Boekhouding API",
        version="0.1.0",
        description=DISCLAIMER,
        docs_url=None, redoc_url=None, openapi_url=None,  # served below, admin only
    )
    app.add_exception_handler(RequestValidationError, validation_handler)

    if cfg.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.cors_origin_list,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-CSRF-Token"],
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    api = APIRouter(prefix="/api")

    @api.get("/health", tags=["meta"])
    def health(db: Session = Depends(get_db)):
        db.execute(text("select 1"))
        return {"status": "ok"}

    @api.get("/openapi.json", include_in_schema=False, dependencies=[Depends(require_admin)])
    def openapi():
        return JSONResponse(app.openapi())

    @api.get("/docs", include_in_schema=False, dependencies=[Depends(require_admin)])
    def docs():
        return get_swagger_ui_html(openapi_url="/api/openapi.json", title="Boekhouding API")

    api.include_router(auth.router)
    api.include_router(users.router)
    api.include_router(audit_log.router)
    api.include_router(settings.router)
    api.include_router(vat.router)
    api.include_router(ledger.router)
    api.include_router(relations.router)
    api.include_router(items.router)
    api.include_router(invoices.router)
    api.include_router(templates.router)
    api.include_router(purchases.router)
    api.include_router(journal.router)
    api.include_router(reports.router)
    api.include_router(periods_router.router)
    app.include_router(api)
    return app


app = create_app()
