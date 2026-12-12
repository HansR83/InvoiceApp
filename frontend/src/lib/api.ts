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

export type CustomerType = "nl" | "eu_business" | "non_eu" | "private";
export interface Address { id?: number; kind: "billing" | "delivery"; street: string; postal_code: string; city: string; country: string }
export interface Contact { id?: number; name: string; function: string; email: string; phone: string }
export interface RelationListItem {
  id: number; code: string | null; name: string; is_company: boolean; is_customer: boolean; is_supplier: boolean;
  customer_type: CustomerType; email: string; phone: string; city: string; country: string; vat_number: string;
  tags: string[]; is_active: boolean; anonymized_at: string | null;
}
export interface Relation extends RelationListItem {
  invoice_email: string; website: string; kvk_number: string; payment_term_days: number | null; iban: string;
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
