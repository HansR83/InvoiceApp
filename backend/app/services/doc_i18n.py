"""Texts printed on invoices and credit invoices, per customer language (nl, en, de).

The app itself stays Dutch; only the document the customer receives is translated. Amounts and
dates keep the Dutch notation (€ 1.234,56 and dd-mm-jjjj) in every language.
"""
from typing import Any

LANGUAGES = ("nl", "en", "de")

LABELS: dict[str, dict[str, str]] = {
    "nl": {
        "invoice": "Factuur", "credit": "Creditfactuur", "invoice_number": "Factuurnummer", "credit_number": "Creditnummer",
        "invoice_date": "Factuurdatum", "supply_date": "Leverdatum", "due_date": "Vervaldatum", "regarding": "Betreft factuur",
        "your_reference": "Uw referentie", "customer_number": "Klantnummer", "attn": "t.a.v.",
        "code": "Code", "description": "Omschrijving", "quantity": "Aantal", "unit": "Eenheid", "price": "Prijs excl.",
        "discount": "Korting", "vat": "Btw", "amount": "Bedrag excl.", "total_net": "Totaal excl. btw",
        "vat_over": "Btw {label} over {net}", "total_due": "Totaal te betalen", "total_credit": "Totaal te crediteren",
        "credit_corrects": "Deze creditfactuur corrigeert factuur {number}.",
        "credit_settle": "Het creditbedrag wordt verrekend met factuur {number} of aan u terugbetaald.",
        "pay_request": "Wij verzoeken u het bedrag van <strong>{amount}</strong> binnen {days} dagen, uiterlijk {due}, over te maken op "
                       "IBAN <strong>{iban}</strong> t.n.v. {name} onder vermelding van factuurnummer {number}.",
        "kvk": "KvK", "vat_id": "Btw-id", "page": "Pagina", "of": "van",
    },
    "en": {
        "invoice": "Invoice", "credit": "Credit note", "invoice_number": "Invoice number", "credit_number": "Credit note number",
        "invoice_date": "Invoice date", "supply_date": "Date of supply", "due_date": "Due date", "regarding": "Relates to invoice",
        "your_reference": "Your reference", "customer_number": "Customer number", "attn": "Attn.",
        "code": "Code", "description": "Description", "quantity": "Quantity", "unit": "Unit", "price": "Price excl.",
        "discount": "Discount", "vat": "VAT", "amount": "Amount excl.", "total_net": "Total excl. VAT",
        "vat_over": "VAT {label} on {net}", "total_due": "Total due", "total_credit": "Total credited",
        "credit_corrects": "This credit note corrects invoice {number}.",
        "credit_settle": "The credited amount will be offset against invoice {number} or refunded to you.",
        "pay_request": "Please pay <strong>{amount}</strong> within {days} days, no later than {due}, to "
                       "IBAN <strong>{iban}</strong> in the name of {name}, quoting invoice number {number}.",
        "kvk": "Chamber of Commerce", "vat_id": "VAT ID", "page": "Page", "of": "of",
    },
    "de": {
        "invoice": "Rechnung", "credit": "Gutschrift", "invoice_number": "Rechnungsnummer", "credit_number": "Gutschriftsnummer",
        "invoice_date": "Rechnungsdatum", "supply_date": "Leistungsdatum", "due_date": "Fällig am", "regarding": "Zu Rechnung",
        "your_reference": "Ihre Referenz", "customer_number": "Kundennummer", "attn": "z. Hd.",
        "code": "Art.-Nr.", "description": "Beschreibung", "quantity": "Menge", "unit": "Einheit", "price": "Preis netto",
        "discount": "Rabatt", "vat": "USt.", "amount": "Betrag netto", "total_net": "Summe netto",
        "vat_over": "USt. {label} auf {net}", "total_due": "Gesamtbetrag", "total_credit": "Gutschriftsbetrag",
        "credit_corrects": "Diese Gutschrift korrigiert Rechnung {number}.",
        "credit_settle": "Der Gutschriftsbetrag wird mit Rechnung {number} verrechnet oder Ihnen erstattet.",
        "pay_request": "Bitte überweisen Sie <strong>{amount}</strong> innerhalb von {days} Tagen, spätestens bis {due}, auf "
                       "IBAN <strong>{iban}</strong>, Kontoinhaber {name}, unter Angabe der Rechnungsnummer {number}.",
        "kvk": "Handelsregister (KvK)", "vat_id": "USt-IdNr.", "page": "Seite", "of": "von",
    },
}

# Short VAT labels in the line and totals columns, by rate kind (standard/zero rates print as a percentage).
VAT_KIND_LABELS = {
    "nl": {"exempt": "vrijgesteld", "reverse_nl": "verlegd", "icp": "0% ICP", "export": "0% export"},
    "en": {"exempt": "exempt", "reverse_nl": "reverse charge", "icp": "0% intra-EU", "export": "0% export"},
    "de": {"exempt": "steuerfrei", "reverse_nl": "Reverse Charge", "icp": "0% innergem.", "export": "0% Ausfuhr"},
}

# Legal VAT notes. Dutch uses the text configured on the VAT rate; other languages use these standard texts.
VAT_NOTES = {
    "en": {"reverse_nl": "VAT reverse-charged", "icp": "Intra-Community supply, VAT reverse-charged",
           "export": "Export outside the EU, zero rate", "exempt": "Exempt from VAT"},
    "de": {"reverse_nl": "Steuerschuldnerschaft des Leistungsempfängers",
           "icp": "Innergemeinschaftliche Lieferung, Steuerschuldnerschaft des Leistungsempfängers",
           "export": "Ausfuhrlieferung, steuerfrei", "exempt": "Steuerfrei"},
}
KOR_NOTE = {"en": "Small businesses scheme (KOR): exempt from VAT",
            "de": "Kleinunternehmerregelung (KOR): steuerfrei"}

COUNTRIES: dict[str, tuple[str, str, str]] = {  # code: (nl, en, de)
    "NL": ("Nederland", "Netherlands", "Niederlande"), "BE": ("België", "Belgium", "Belgien"),
    "DE": ("Duitsland", "Germany", "Deutschland"), "FR": ("Frankrijk", "France", "Frankreich"),
    "LU": ("Luxemburg", "Luxembourg", "Luxemburg"), "AT": ("Oostenrijk", "Austria", "Österreich"),
    "ES": ("Spanje", "Spain", "Spanien"), "IT": ("Italië", "Italy", "Italien"), "DK": ("Denemarken", "Denmark", "Dänemark"),
    "SE": ("Zweden", "Sweden", "Schweden"), "FI": ("Finland", "Finland", "Finnland"), "PL": ("Polen", "Poland", "Polen"),
    "PT": ("Portugal", "Portugal", "Portugal"), "IE": ("Ierland", "Ireland", "Irland"), "CZ": ("Tsjechië", "Czechia", "Tschechien"),
    "SK": ("Slowakije", "Slovakia", "Slowakei"), "SI": ("Slovenië", "Slovenia", "Slowenien"), "HU": ("Hongarije", "Hungary", "Ungarn"),
    "RO": ("Roemenië", "Romania", "Rumänien"), "BG": ("Bulgarije", "Bulgaria", "Bulgarien"), "HR": ("Kroatië", "Croatia", "Kroatien"),
    "GR": ("Griekenland", "Greece", "Griechenland"), "CY": ("Cyprus", "Cyprus", "Zypern"), "MT": ("Malta", "Malta", "Malta"),
    "EE": ("Estland", "Estonia", "Estland"), "LV": ("Letland", "Latvia", "Lettland"), "LT": ("Litouwen", "Lithuania", "Litauen"),
    "GB": ("Verenigd Koninkrijk", "United Kingdom", "Vereinigtes Königreich"), "CH": ("Zwitserland", "Switzerland", "Schweiz"),
    "NO": ("Noorwegen", "Norway", "Norwegen"), "US": ("Verenigde Staten", "United States", "Vereinigte Staaten"),
    "CA": ("Canada", "Canada", "Kanada"), "AU": ("Australië", "Australia", "Australien"), "CN": ("China", "China", "China"),
    "JP": ("Japan", "Japan", "Japan"), "TR": ("Turkije", "Turkey", "Türkei"), "MA": ("Marokko", "Morocco", "Marokko"),
    "SR": ("Suriname", "Suriname", "Suriname"), "IN": ("India", "India", "Indien"), "AE": ("Verenigde Arabische Emiraten",
          "United Arab Emirates", "Vereinigte Arabische Emirate"),
}


def lang_of(value: Any) -> str:
    return value if value in LANGUAGES else "nl"


def country_name(code: str, lang: str = "nl") -> str:
    names = COUNTRIES.get((code or "").upper())
    return names[LANGUAGES.index(lang_of(lang))] if names else code
