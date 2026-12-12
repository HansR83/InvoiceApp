// All timestamps come from the API in UTC; we always show them in Europe/Amsterdam.
export const TIMEZONE = "Europe/Amsterdam";

const dateFmt = new Intl.DateTimeFormat("nl-NL", { timeZone: TIMEZONE, day: "2-digit", month: "2-digit", year: "numeric" });
const timeFmt = new Intl.DateTimeFormat("nl-NL", { timeZone: TIMEZONE, hour: "2-digit", minute: "2-digit", second: "2-digit" });
const moneyFmt = new Intl.NumberFormat("nl-NL", { style: "currency", currency: "EUR", minimumFractionDigits: 2 });

/** dd-mm-yyyy */
export function formatDate(value: string | Date | null | undefined): string {
  if (!value) return "";
  // Plain dates (yyyy-mm-dd) are calendar dates, not instants: format without tz shifts.
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const [y, m, d] = value.split("-");
    return `${d}-${m}-${y}`;
  }
  return dateFmt.format(new Date(value)).replace(/\//g, "-");
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "";
  return `${formatDate(value)} ${timeFmt.format(new Date(value))}`;
}

/** € 1.234,56 — amounts arrive as decimal strings and are never parsed through float arithmetic for storage. */
export function formatMoney(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "";
  return moneyFmt.format(Number(value)).replace(/ /g, " ");
}
