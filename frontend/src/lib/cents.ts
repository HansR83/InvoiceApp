/**
 * Exact money arithmetic for on-screen previews, in integer cents (never floats).
 * The backend recalculates and is always authoritative.
 */
export function toCents(decimal: string): number | null {
  const m = decimal.trim().match(/^(-?)(\d+)(?:\.(\d{1,2}))?$/);
  if (!m) return null;
  const cents = Number(m[2]) * 100 + Number((m[3] ?? "").padEnd(2, "0"));
  return m[1] ? -cents : cents;
}

export function centsToDecimal(cents: number): string {
  const sign = cents < 0 ? "-" : "";
  const a = Math.abs(cents);
  return `${sign}${Math.floor(a / 100)}.${String(a % 100).padStart(2, "0")}`;
}

/** VAT on a net amount, rounded half up (away from zero) to whole cents, like the backend. */
export function vatCents(netCents: number, percentage: string): number {
  const m = percentage.match(/^(\d+)(?:\.(\d{1,2}))?/);
  const bp = m ? Number(m[1]) * 100 + Number((m[2] ?? "").padEnd(2, "0")) : 0; // 21.00% -> 2100
  const raw = Math.abs(netCents) * bp;
  const v = Math.floor((raw + 5000) / 10000);
  return netCents < 0 ? -v : v;
}
