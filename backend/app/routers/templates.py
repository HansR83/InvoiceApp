from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import nlformat as fmt
from app.core.money import to_money
from app.core.errors import AppError, not_found
from app.db import get_db
from app.deps import AuthContext, require_admin, require_any
from app.models.sales import InvoiceTemplate, ReminderTemplate
from app.schemas.sales import ReminderTemplateIn, ReminderTemplateOut, TemplateIn, TemplateOut
from app.services import audit, documents
from app.services.company import get_company

router = APIRouter(tags=["templates"])


@router.get("/invoice-templates", response_model=list[TemplateOut])
def list_templates(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return db.scalars(select(InvoiceTemplate).order_by(InvoiceTemplate.is_default.desc(), InvoiceTemplate.name)).all()


def _save(db: Session, tpl: InvoiceTemplate, data: TemplateIn) -> None:
    clash = db.scalar(select(InvoiceTemplate.id).where(InvoiceTemplate.name == data.name, InvoiceTemplate.id != (tpl.id or 0)))
    if clash:
        raise AppError(409, "name_taken", "Er bestaat al een sjabloon met deze naam.")
    if data.is_default:
        db.execute(update(InvoiceTemplate).values(is_default=False))
    elif tpl.is_default:
        raise AppError(409, "need_default", "Er moet altijd één standaardsjabloon zijn. Maak eerst een ander sjabloon standaard.")
    for k, v in data.model_dump().items():
        setattr(tpl, k, v)


@router.post("/invoice-templates", response_model=TemplateOut, status_code=201)
def create_template(data: TemplateIn, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    tpl = InvoiceTemplate()
    _save(db, tpl, data)
    db.add(tpl)
    db.flush()
    audit.record(db, user_id=ctx.user.id, action="create", entity_type="invoice_template", entity_id=tpl.id,
                 new=audit.snapshot(tpl), ip=ctx.ip)
    db.commit()
    return tpl


@router.put("/invoice-templates/{template_id}", response_model=TemplateOut)
def update_template(template_id: int, data: TemplateIn, ctx: AuthContext = Depends(require_admin), db: Session = Depends(get_db)):
    tpl = db.get(InvoiceTemplate, template_id)
    if not tpl:
        raise not_found("Sjabloon")
    before = audit.snapshot(tpl)
    _save(db, tpl, data)
    db.flush()
    old, new = audit.diff(before, audit.snapshot(tpl))
    if new:
        audit.record(db, user_id=ctx.user.id, action="update", entity_type="invoice_template", entity_id=tpl.id,
                     old=old, new=new, ip=ctx.ip)
    db.commit()
    return tpl


def sample_document(db: Session, lang: str = "nl") -> dict:
    """Example invoice for the template preview, using the real company details."""
    c = get_company(db)
    seller = {k: getattr(c, k) or "" for k in ("name", "street", "postal_code", "city", "country", "kvk_number",
                                                  "vat_number", "iban", "bic", "email", "phone", "website")}
    seller["name"] = seller["name"] or "Uw Bedrijf BV"
    lines = [("Advieswerkzaamheden november", Decimal("12.5"), "uur", Decimal("95.00"), Decimal(0), "21%"),
             ("Handboek boekhouden", Decimal(2), "stuk", Decimal("34.95"), Decimal(10), "9%")]
    nets = [to_money(q * p * (100 - d) / 100) for _, q, _, p, d, _ in lines]
    vat = [to_money(nets[0] * Decimal("0.21")), to_money(nets[1] * Decimal("0.09"))]
    today = date.today()
    return {
        "seller": seller,
        "buyer": {"name": "Voorbeeldklant BV", "contact": "Jan Jansen", "street": "Voorbeeldstraat 1", "postal_code": "1234 AB",
                  "city": "Utrecht", "country": "NL", "country_name": documents.country_name("NL", lang), "code": "K0001"},
        "language": lang, "show_discount": True,
        "lines": [{"sku": f"ART-{i + 1}", "description": d, "quantity": fmt.number(q), "unit": u, "unit_price": fmt.money(p),
                   "discount": fmt.percentage(dc) if dc else "", "vat_label": lbl, "net": fmt.money(n)}
                  for i, ((d, q, u, p, dc, lbl), n) in enumerate(zip(lines, nets))],
        "per_rate": [{"label": "21%", "net": fmt.money(nets[0]), "vat": fmt.money(vat[0])},
                     {"label": "9%", "net": fmt.money(nets[1]), "vat": fmt.money(vat[1])}],
        "totals": {"net": fmt.money(sum(nets)), "vat": fmt.money(sum(vat)), "gross": fmt.money(sum(nets) + sum(vat))},
        "vat_texts": [c.kor_text] if c.kor_enabled else [], "terms": c.terms_and_conditions, "footer": c.invoice_footer,
        "credited_number": None, "is_credit": False, "number": f"{today.year}-0001", "invoice_date": fmt.dmy(today),
        "due_date": fmt.dmy(today + timedelta(days=c.default_payment_term_days)), "supply_date": "",
        "payment_term_days": c.default_payment_term_days, "reference": "PO-4711", "intro_text": "",
        "logo_data_uri": documents.logo_data_uri(c.logo_path, c.logo_mime),
    }


@router.post("/invoice-templates/preview")
def preview(data: TemplateIn, lang: Literal["nl", "en", "de"] = "nl", _: AuthContext = Depends(require_any),
            db: Session = Depends(get_db)):
    """PDF of a sample invoice with the (unsaved) template settings: the preview is the real PDF."""
    tpl = InvoiceTemplate(**data.model_dump())
    doc = sample_document(db, lang)
    if not tpl.show_logo:
        doc["logo_data_uri"] = None
    if tpl.footer_text:
        doc["footer"] = "\n".join(x for x in (doc["footer"], tpl.footer_text) if x)
    pdf = documents.html_to_pdf(documents.render_invoice_html(doc, tpl))
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="voorbeeld.pdf"'})


@router.get("/reminder-templates", response_model=list[ReminderTemplateOut])
def list_reminder_templates(_: AuthContext = Depends(require_any), db: Session = Depends(get_db)):
    return db.scalars(select(ReminderTemplate).order_by(ReminderTemplate.level)).all()


@router.put("/reminder-templates/{level}", response_model=ReminderTemplateOut)
def update_reminder_template(level: int, data: ReminderTemplateIn, ctx: AuthContext = Depends(require_admin),
                             db: Session = Depends(get_db)):
    rt = db.get(ReminderTemplate, level)
    if not rt:
        raise not_found("Herinneringssjabloon")
    sample = {"number": "2026-0001", "invoice_date": "01-01-2026", "due_date": "31-01-2026", "open_amount": "€ 100,00",
              "total": "€ 100,00", "iban": "NL00BANK0123456789", "company_name": "Bedrijf", "customer_name": "Klant",
              "is_consumer": True, "collection_costs": "€ 40,00"}
    try:
        documents.render_text(data.subject, sample)
        documents.render_text(data.body, sample)
    except Exception as exc:  # noqa: BLE001
        raise AppError(422, "template_error", f"Fout in het sjabloon: {exc}")
    before = audit.snapshot(rt)
    for k, v in data.model_dump().items():
        setattr(rt, k, v)
    db.flush()
    old, new = audit.diff(before, audit.snapshot(rt))
    if new:
        audit.record(db, user_id=ctx.user.id, action="update", entity_type="reminder_template", entity_id=level,
                     old=old, new=new, ip=ctx.ip)
    db.commit()
    return rt
