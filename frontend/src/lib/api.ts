export interface ApiErrorBody {
  code: string;
  message: string;
  fields?: { field: string; message: string }[];
}

export class ApiError extends Error {
  status: number;
  code: string;
  fields: { field: string; message: string }[];

  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.status = status;
    this.code = body.code;
    this.fields = body.fields ?? [];
  }

  fieldError(name: string): string | undefined {
    return this.fields.find((f) => f.field === name)?.message;
  }
}

function readCookie(name: string): string | undefined {
  return document.cookie
    .split("; ")
    .find((c) => c.startsWith(name + "="))
    ?.split("=")[1];
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

export async function api<T>(path: string, options: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = options;
  const method = (rest.method ?? "GET").toUpperCase();
  const h = new Headers(headers);
  if (json !== undefined) h.set("Content-Type", "application/json");
  if (!["GET", "HEAD"].includes(method)) {
    const csrf = readCookie("ia_csrf");
    if (csrf) h.set("X-CSRF-Token", csrf);
  }
  const res = await fetch(`/api${path}`, {
    ...rest,
    method,
    headers: h,
    credentials: "same-origin",
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail: ApiErrorBody =
      typeof data?.detail === "object" && data.detail
        ? data.detail
        : { code: "error", message: typeof data?.detail === "string" ? data.detail : "Er is iets misgegaan." };
    if (res.status === 401 && !path.startsWith("/auth/login") && onUnauthorized) onUnauthorized();
    throw new ApiError(res.status, detail);
  }
  return data as T;
}

export type Role = "admin" | "boekhouder" | "medewerker" | "alleen_lezen";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  must_change_password: boolean;
  totp_enabled: boolean;
  locked_until: string | null;
  last_login_at: string | null;
  created_at: string;
}

export interface Me extends User {
  csrf_token: string;
}

export interface AuditEntry {
  id: number;
  occurred_at: string;
  user_id: number | null;
  user_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  old_value: Record<string, unknown> | null;
  new_value: Record<string, unknown> | null;
  ip_address: string | null;
  note: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export function fieldErrors(e: unknown): Record<string, string> {
  if (!(e instanceof ApiError)) return {};
  return Object.fromEntries(e.fields.map((f) => [f.field, f.message]));
}

export async function download(path: string, fallbackName: string) {
  const res = await fetch(`/api${path}`, { credentials: "same-origin" });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(res.status, data?.detail ?? { code: "error", message: "Downloaden mislukt." });
  }
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") ?? "";
  const name = cd.match(/filename="([^"]+)"/)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export async function upload<T>(path: string, file: File): Promise<T> {
  const fd = new FormData();
  fd.append("file", file);
  return api<T>(path, { method: "POST", body: fd });
}

// ---- Phase 2 types ----
export type LegalForm = "eenmanszaak" | "vof" | "maatschap" | "bv" | "nv" | "stichting" | "vereniging" | "anders";

export interface CompanySettings {
  name: string; legal_form: LegalForm; street: string; postal_code: string; city: string; country: string;
  kvk_number: string; vat_number: string; iban: string; bic: string; email: string; phone: string; website: string;
  has_logo: boolean; default_payment_term_days: number; invoice_number_format: string; credit_number_format: string;
  kor_enabled: boolean; kor_text: string; invoice_footer: string; terms_and_conditions: string;
  updated_at: string | null; missing_for_invoicing: string[];
}

export type VatKind = "standard" | "zero" | "exempt" | "reverse_nl" | "icp" | "export";
export interface VatRate {
  id: number; code: string; description: string; kind: VatKind; percentage: string; valid_from: string;
  valid_to: string | null; sales_rubriek: string | null; purchase_rubriek: string | null; invoice_text: string | null;
  requires_customer_vat_id: boolean; is_active: boolean;
}

export type AccountType = "asset" | "liability" | "equity" | "revenue" | "expense";
export interface LedgerAccount {
  id: number; code: string; name: string; account_type: AccountType; rgs_code: string | null; category: string;
  system_role: string | null; is_active: boolean;
}

export type InvoiceLanguage = "nl" | "en" | "de";
export type CustomerType = "nl" | "eu_business" | "non_eu" | "private";
export interface Address { id?: number; kind: "billing" | "delivery"; street: string; postal_code: string; city: string; country: string }
export interface Contact { id?: number; name: string; function: string; email: string; phone: string }
export interface RelationListItem {
  id: number; code: string | null; name: string; is_company: boolean; is_customer: boolean; is_supplier: boolean;
  customer_type: CustomerType; email: string; phone: string; city: string; country: string; vat_number: string;
  tags: string[]; is_active: boolean; anonymized_at: string | null;
}
export interface Relation extends RelationListItem {
  invoice_email: string; website: string; kvk_number: string; payment_term_days: number | null; iban: string; language: InvoiceLanguage;
  bic: string; notes: string; vies_valid: boolean | null; vies_checked_at: string | null; vies_name: string | null;
  vies_address: string | null; created_at: string; updated_at: string; addresses: Address[]; contacts: Contact[];
  has_financial_records: boolean;
}
export interface TimelineItem {
  type: string; id: number; occurred_at: string; title: string; body: string; amount: string | null;
  user_email: string | null; link: string | null; editable: boolean;
}
export interface Timeline {
  items: TimelineItem[];
  balance: { receivable_open: string; receivable_overdue: string; payable_open: string; invoiced_this_year: string };
}
export interface ImportResult { dry_run: boolean; created: number; updated: number; errors: { row: number; message: string }[] }

// ---- Phase 3 types ----
export interface Item {
  id: number; sku: string; name: string; description: string; unit: string; sales_price: string; purchase_price: string;
  vat_code: string; revenue_account_id: number | null; is_active: boolean; track_stock: boolean; stock_quantity: string;
  low_stock_threshold: string | null; low_stock: boolean; updated_at: string;
}
export interface StockMovement { id: number; movement_date: string; quantity: string; kind: string; reason: string; source_type: string | null; source_id: number | null; created_at: string }

export type InvoiceStatus = "concept" | "final" | "sent" | "partially_paid" | "paid" | "credited";
export interface InvoiceLine {
  id?: number; item_id: number | null; description: string; quantity: string; unit: string; unit_price: string;
  discount_percentage: string; vat_code: string; revenue_account_id: number | null;
  vat_percentage?: string; net_amount?: string; vat_amount?: string;
}
export interface InvoiceListItem {
  id: number; kind: "invoice" | "credit"; status: InvoiceStatus; number: string | null; relation_id: number; relation_name: string;
  invoice_date: string; due_date: string; total_net: string; total_vat: string; total_gross: string; amount_paid: string;
  amount_credited: string; open_amount: string; overdue: boolean; reminder_level: number;
}
export interface Payment { id: number; payment_date: string; amount: string; method: string; reference: string; reverses_payment_id: number | null; created_at: string }
export interface Reminder { id: number; level: number; sent_at: string; emailed_to: string | null; document_id: number | null }
export interface Invoice extends InvoiceListItem {
  supply_date: string | null; payment_term_days: number; reference: string; intro_text: string; footer_text: string;
  template_id: number | null; credited_invoice_id: number | null; credited_invoice_number: string | null; kor_applied: boolean;
  snapshot: Record<string, unknown> | null; pdf_document_id: number | null; finalized_at: string | null; sent_at: string | null;
  created_at: string; lines: InvoiceLine[]; payments: Payment[]; reminders: Reminder[]; credit_notes: InvoiceListItem[];
  vat_texts: string[]; problems: string[];
}
export interface InvoiceTemplate {
  id: number; name: string; is_default: boolean; primary_color: string; font_family: string; show_logo: boolean;
  header_text: string; footer_text: string; options: Record<string, boolean>;
}
export interface ReminderTemplate { level: number; name: string; subject: string; body: string; days_after_due: number }
export interface CalcResult {
  lines: { net: string; vat: string; gross: string }[]; per_rate: { code: string; percentage: string; net: string; vat: string }[];
  net: string; vat: string; gross: string; invoice_texts: string[]; kor: boolean;
}

/** Raw bytes of an API response (used for in-page PDF rendering; no blob: URLs, which the CSP blocks). */
export async function fetchBytes(path: string, init?: RequestInit & { json?: unknown }): Promise<ArrayBuffer> {
  const h = new Headers(init?.headers);
  if (init?.json !== undefined) h.set("Content-Type", "application/json");
  const method = (init?.method ?? "GET").toUpperCase();
  if (method !== "GET") {
    const csrf = readCookie("ia_csrf");
    if (csrf) h.set("X-CSRF-Token", csrf);
  }
  const res = await fetch(`/api${path}`, { ...init, method, headers: h, credentials: "same-origin",
    body: init?.json !== undefined ? JSON.stringify(init.json) : init?.body });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(res.status, data?.detail ?? { code: "error", message: "Laden mislukt." });
  }
  return res.arrayBuffer();
}

// ---- Phase 4 types ----
export type PurchaseStatus = "concept" | "open" | "partially_paid" | "paid";
export interface PurchaseLine {
  id?: number; description: string; net_amount: string; vat_code: string; reverse_rate_code: string | null;
  vat_percentage?: string; vat_amount: string; vat_override?: boolean; account_id: number; item_id: number | null; quantity: string | null;
}
export interface PurchaseListItem {
  id: number; status: PurchaseStatus; relation_id: number; relation_name: string; supplier_invoice_number: string;
  invoice_date: string; due_date: string; description: string; total_net: string; total_vat: string; total_reverse_vat: string;
  total_gross: string; amount_paid: string; open_amount: string; overdue: boolean; has_document: boolean;
}
export interface Purchase extends PurchaseListItem {
  document_id: number | null; document_mime: string | null; booked_at: string | null; journal_entry_id: number | null;
  created_at: string; lines: PurchaseLine[]; payments: Payment[]; problems: string[];
}
export type JournalCode = "sales" | "purchase" | "bank" | "cash" | "memorial" | "opening" | "closing";
export interface JournalLine {
  id: number; account_id: number; account_code: string; account_name: string; description: string; debit: string; credit: string;
  vat_code: string | null; relation_id: number | null;
}
export interface JournalEntry {
  id: number; number: string; journal: JournalCode; entry_date: string; description: string; source_type: string | null;
  source_id: number | null; source_link: string | null; relation_id: number | null; relation_name: string | null;
  reverses_entry_id: number | null; reversed_by_id: number | null; created_at: string; total: string; lines: JournalLine[];
}
export interface BalanceAccount { account_id: number | null; code: string; name: string; amount: string }
export interface BalanceCategory { category: string; total: string; accounts: BalanceAccount[] }
export interface BalanceSheet {
  as_of: string; assets: BalanceCategory[]; liabilities: BalanceCategory[]; total_assets: string; total_liabilities: string;
  balanced: boolean; result_current_year: string;
}
export interface LedgerCard {
  account: { id: number; code: string; name: string; account_type: AccountType }; date_from: string; date_to: string;
  opening: string; closing: string; total_debit: string; total_credit: string;
  lines: { entry_id: number; number: string; journal: JournalCode; date: string; description: string; relation_name: string | null;
    debit: string; credit: string; balance: string; source_type: string | null; source_id: number | null }[];
}
export interface ProfitLoss {
  date_from: string; date_to: string; revenue: string; costs: string; result: string;
  groups: { side: "revenue" | "costs"; category: string; total: string; accounts: BalanceAccount[] }[];
}
export interface TrialBalanceRow {
  account_id: number; code: string; name: string; account_type: AccountType; category: string; opening_debit: string; opening_credit: string;
  debit: string; credit: string; closing_debit: string; closing_credit: string;
}
export interface TrialBalance { date_from: string; date_to: string; rows: TrialBalanceRow[]; totals: Omit<TrialBalanceRow, "account_id" | "code" | "name" | "account_type" | "category">; balanced: boolean }
export type AgingBucket = "not_due" | "d0_30" | "d31_60" | "d61_90" | "d90_plus";
export interface Aging {
  kind: "debtors" | "creditors"; as_of: string; totals: Record<AgingBucket | "total", string>;
  relations: ({ relation_id: number; relation_name: string; total: string; items: { number: string; invoice_date: string; due_date: string;
    open_amount: string; days_late: number; bucket: AgingBucket; link: string }[] } & Record<AgingBucket, string>)[];
}
export interface Dashboard {
  year: number; months: { month: number; revenue: string; costs: string; result: string }[];
  revenue_year: string; costs_year: string; result_year: string; revenue_month: string; costs_month: string; receivables: string; payables: string;
  vat_balance: string; liquid: string; overdue_sales: number; overdue_purchases: number; concept_sales: number; concept_purchases: number;
}

// ---- Phase 5 types ----
export interface CheckItem { key: string; label: string; ok: boolean; detail: string | null; link?: string | null }
export type VatPeriodStatus = "open" | "filed";
export interface VatPeriod {
  id: number; label: string; start_date: string; end_date: string; frequency: "month" | "quarter" | "year"; status: VatPeriodStatus;
  filed_at: string | null; filed_by: string | null; settlement_entry_id: number | null; ended: boolean;
}
export interface BookYear {
  id: number; name: string; start_date: string; end_date: string; status: "open" | "closed"; closed_at: string | null;
  closed_by: string | null; closing_entry_id: number | null; result: string; contains_today: boolean;
}
export interface BookYearDetail extends BookYear {
  previous: { id: number; name: string; status: "open" | "closed" } | null; checklist: CheckItem[]; vat_periods: VatPeriod[];
  opening_balance: BalanceSheet | null;
}
export interface VatItem { kind: string; id: number; number: string; relation_name: string; date: string; net: string; vat: string; link: string | null }
export interface VatRubriek {
  section: string; code: string; label: string; has_vat: boolean; net: string; vat: string | null; net_rounded: string;
  vat_rounded: string | null; items: VatItem[];
}
export interface VatReturn {
  label: string; date_from: string; date_to: string; sections: Record<string, string>; rubrieken: VatRubriek[];
  corrections_5a: { vat: string; items: VatItem[] };
  "5a": string; "5a_rounded": string; "5b": string; "5b_rounded": string; "5b_items": VatItem[]; "5c": string; "5c_rounded": string;
  total: string; total_rounded: string; ledger: { "5a": string; "5b": string; matches: boolean };
  not_in_return: (VatItem & { reason: string })[]; kor_invoices: number;
}
export interface IcpOverview {
  label: string; date_from: string; date_to: string; total: string;
  rows: { country: string; vat_number: string; relation_name: string; relation_id: number; amount: string; amount_rounded: string;
    missing_vat_number: boolean; invoices: { id: number; number: string; date: string; amount: string }[] }[];
}
export interface CompareAccount extends BalanceAccount { previous: string }
export interface CompareCategory { side?: string; category: string; total: string; previous_total: string; accounts: CompareAccount[] }
export interface ProfitLossCompare extends Omit<ProfitLoss, "groups"> {
  groups: (CompareCategory & { side: "revenue" | "costs" })[];
  previous: { date_from: string; date_to: string; revenue: string; costs: string; result: string };
}
export interface BalanceSheetCompare extends Omit<BalanceSheet, "assets" | "liabilities"> {
  assets: CompareCategory[]; liabilities: CompareCategory[]; book_year: string; year_closed: boolean;
  previous: { as_of: string; total_assets: string; total_liabilities: string };
}
export interface AnnualSummary {
  book_year: { id: number; name: string; start_date: string; end_date: string; status: string }; as_of: string; is_final: boolean; closed: boolean;
  profit_loss: ProfitLossCompare; balance: BalanceSheetCompare;
  vat: { periods: { id: number; label: string; status: VatPeriodStatus; "5a": string; "5b": string; total: string }[]; "5a": string; "5b": string; total: string };
  debtors: { total: string; relations: { name: string; total: string }[] }; creditors: { total: string; relations: { name: string; total: string }[] };
}
