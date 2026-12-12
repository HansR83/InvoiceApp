"""Rendering of invoices, credit notes and reminder letters: Jinja2 HTML -> WeasyPrint PDF.

The same HTML is used for the PDF and the preview, and the preview shown in the browser is the
PDF itself, so what you see is exactly what is sent."""
import base64
import hashlib
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from sqlalchemy.orm import Session

from app.core import nlformat as fmt
from app.models.documents import StoredDocument
from app.models.sales import InvoiceTemplate
from app.services import doc_i18n, storage

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"
_env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=select_autoescape(["html"]))
# Reminder texts are user-editable: render them in a sandbox with autoescape off (plain text).
from jinja2.sandbox import SandboxedEnvironment  # noqa: E402

_text_env = SandboxedEnvironment(autoescape=False, undefined=StrictUndefined)

FONTS = {
    "Helvetica": "'Liberation Sans', Helvetica, Arial, sans-serif",
    "Serif": "'Liberation Serif', 'Times New Roman', Georgia, serif",
    "DejaVu Sans": "'DejaVu Sans', Verdana, sans-serif",
}

def country_name(code: str, lang: str = "nl") -> str:
    return doc_i18n.country_name(code, lang)


def logo_data_uri(logo_path: str | None, mime: str | None) -> str | None:
    if not logo_path:
        return None
    try:
        data = storage.read(logo_path)
    except OSError:
        return None
    return f"data:{mime or 'image/png'};base64,{base64.b64encode(data).decode()}"


def template_context(tpl: InvoiceTemplate, lang: str = "nl") -> dict[str, Any]:
    lang = doc_i18n.lang_of(lang)
    return {"tpl": tpl, "font_stack": FONTS.get(tpl.font_family, FONTS["Helvetica"]), "L": doc_i18n.LABELS[lang], "lang": lang,
            "country": lambda code: doc_i18n.country_name(code, lang)}


def render_invoice_html(doc: dict[str, Any], tpl: InvoiceTemplate, draft: bool = False) -> str:
    """doc is the invoice 'view model' (see services.sales.document_data)."""
    ctx = template_context(tpl, doc.get("language", "nl"))
    title = ctx["L"]["credit" if doc.get("is_credit") else "invoice"]
    return _env.get_template("invoice.html").render(**doc, **ctx, draft=draft, title=f"{title} {doc.get('number') or 'concept'}")


def render_reminder_html(doc: dict[str, Any], tpl: InvoiceTemplate) -> str:
    return _env.get_template("reminder.html").render(**doc, **template_context(tpl), draft=False,
                                                      title=doc["subject"])


def render_report_html(template: str, context: dict[str, Any]) -> str:
    return _env.get_template(template).render(**context)


def render_text(source: str, context: dict[str, Any]) -> str:
    return _text_env.from_string(source).render(**context)


def html_to_pdf(html: str) -> bytes:
    from weasyprint import HTML  # imported lazily: heavy, and needs system libraries
    return HTML(string=html, base_url=str(TEMPLATE_DIR)).write_pdf()


def store(db: Session, kind: str, filename: str, data: bytes, mime: str, user_id: int | None) -> StoredDocument:
    d = StoredDocument(kind=kind, filename=filename, mime_type=mime, size=len(data),
                       sha256=hashlib.sha256(data).hexdigest(), data=data, created_by=user_id)
    db.add(d)
    db.flush()
    return d


def vat_label(code: str, kind: str, percentage: Decimal, lang: str = "nl") -> str:
    if kind in ("standard", "zero"):
        return fmt.percentage(percentage)
    return doc_i18n.VAT_KIND_LABELS[doc_i18n.lang_of(lang)].get(kind, code)


__all__ = ["date", "fmt"]
