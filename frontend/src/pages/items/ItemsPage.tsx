import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, FormError } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Checkbox, Textarea } from "@/components/ui/textarea";
import { useDebounced } from "@/hooks/useDebounced";
import { api, fieldErrors, type Item, type LedgerAccount, type Page, type StockMovement, type VatRate } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";

/** Accepts Dutch decimals (1.234,56 or 12,5) and returns a dotted decimal string for the API. */
export function toDecimal(text: string): string {
  const t = text.trim().replace(/\s|€/g, "");
  if (!t) return "0";
  return t.includes(",") ? t.replace(/\./g, "").replace(",", ".") : t;
}
/** Shows a decimal string with a comma (no thousands separators: suitable for input fields). */
export function fromDecimal(v: string | null | undefined, decimals?: number): string {
  if (v === null || v === undefined || v === "") return "";
  const n = decimals === undefined ? v : Number(v).toFixed(decimals);
  return String(n).replace(".", ",");
}
export function formatQty(v: string): string {
  return Number(v).toLocaleString("nl-NL", { maximumFractionDigits: 3 });
}

type Form = Omit<Item, "id" | "stock_quantity" | "low_stock" | "updated_at" | "sales_price" | "purchase_price" | "low_stock_threshold"> & {
  sales_price: string; purchase_price: string; low_stock_threshold: string;
};
const EMPTY: Form = { sku: "", name: "", description: "", unit: "stuk", sales_price: "", purchase_price: "", vat_code: "HOOG",
  revenue_account_id: null, is_active: true, track_stock: false, low_stock_threshold: "" };

function ItemForm({ item, onDone }: { item: Item | null; onDone: () => void }) {
  const { t } = useTranslation();
  const [f, setF] = useState<Form>(item ? {
    ...item, sales_price: fromDecimal(item.sales_price), purchase_price: fromDecimal(item.purchase_price),
    low_stock_threshold: fromDecimal(item.low_stock_threshold),
  } : EMPTY);
  const vat = useQuery({ queryKey: ["vat-rates", "today"], queryFn: () => api<VatRate[]>(`/vat-rates?on=${new Date().toISOString().slice(0, 10)}`) });
  const accounts = useQuery({ queryKey: ["ledger-accounts"], queryFn: () => api<LedgerAccount[]>("/ledger-accounts") });
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, sales_price: toDecimal(f.sales_price), purchase_price: toDecimal(f.purchase_price),
        low_stock_threshold: f.track_stock && f.low_stock_threshold ? toDecimal(f.low_stock_threshold) : null };
      return item ? api<Item>(`/items/${item.id}`, { method: "PUT", json: body }) : api<Item>("/items", { method: "POST", json: body });
    },
    onSuccess: onDone,
  });
  const errs = fieldErrors(save.error);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF({ ...f, [k]: v });
  return (
    <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }} noValidate>
      <FormError message={save.error?.message} />
      <div className="grid gap-4 sm:grid-cols-[1fr_2fr]">
        <Field id="it-sku" label={t("items.sku")} error={errs.sku}><Input value={f.sku} onChange={(e) => set("sku", e.target.value)} required /></Field>
        <Field id="it-name" label={t("items.name")} error={errs.name}><Input value={f.name} onChange={(e) => set("name", e.target.value)} required /></Field>
      </div>
      <Field id="it-desc" label={t("items.description")} error={errs.description}><Textarea value={f.description} onChange={(e) => set("description", e.target.value)} /></Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field id="it-price" label={t("items.salesPrice")} error={errs.sales_price}><Input inputMode="decimal" value={f.sales_price} onChange={(e) => set("sales_price", e.target.value)} /></Field>
        <Field id="it-pprice" label={t("items.purchasePrice")} error={errs.purchase_price}><Input inputMode="decimal" value={f.purchase_price} onChange={(e) => set("purchase_price", e.target.value)} /></Field>
        <Field id="it-unit" label={t("items.unit")} error={errs.unit}><Input value={f.unit} onChange={(e) => set("unit", e.target.value)} /></Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="it-vat" label={t("items.vatCode")} error={errs.vat_code}>
          <Select value={f.vat_code} onChange={(e) => set("vat_code", e.target.value)}>
            {vat.data?.map((r) => <option key={r.id} value={r.code}>{r.code} – {r.description}</option>)}
          </Select>
        </Field>
        <Field id="it-acc" label={t("items.revenueAccount")} error={errs.revenue_account_id}>
          <Select value={f.revenue_account_id ?? ""} onChange={(e) => set("revenue_account_id", e.target.value ? Number(e.target.value) : null)}>
            <option value="">{t("items.revenueDefault")}</option>
            {accounts.data?.filter((a) => a.account_type === "revenue" && a.is_active).map((a) => <option key={a.id} value={a.id}>{a.code} {a.name}</option>)}
          </Select>
        </Field>
      </div>
      <div className="flex flex-wrap gap-6">
        <Checkbox id="it-active" label={t("items.active")} checked={f.is_active} onChange={(v) => set("is_active", v)} />
        <Checkbox id="it-stock" label={t("items.trackStock")} checked={f.track_stock} onChange={(v) => set("track_stock", v)} />
      </div>
      {f.track_stock && (
        <Field id="it-low" label={t("items.lowThreshold")} error={errs.low_stock_threshold}>
          <Input inputMode="decimal" value={f.low_stock_threshold} onChange={(e) => set("low_stock_threshold", e.target.value)} />
        </Field>
      )}
      <div className="flex justify-end"><Button type="submit" disabled={save.isPending}>{t("common.save")}</Button></div>
    </form>
  );
}

function StockPanel({ item, canCorrect, onDone }: { item: Item; canCorrect: boolean; onDone: () => void }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [qty, setQty] = useState("");
  const [reason, setReason] = useState("");
  const moves = useQuery({ queryKey: ["stock", item.id], queryFn: () => api<StockMovement[]>(`/items/${item.id}/stock`) });
  const correct = useMutation({
    mutationFn: () => api<Item>(`/items/${item.id}/stock`, { method: "POST", json: { quantity: toDecimal(qty), reason } }),
    onSuccess: () => { setQty(""); setReason(""); qc.invalidateQueries({ queryKey: ["stock", item.id] }); onDone(); },
  });
  const errs = fieldErrors(correct.error);
  return (
    <div className="grid gap-4">
      <p className="text-sm">{t("items.stock")}: <strong>{formatQty(item.stock_quantity)} {item.unit}</strong></p>
      {canCorrect && (
        <form className="grid gap-3 sm:grid-cols-[8rem_1fr_auto] sm:items-end" onSubmit={(e) => { e.preventDefault(); correct.mutate(); }}>
          <Field id="st-qty" label={t("items.correctionQty")} error={errs.quantity}><Input inputMode="decimal" value={qty} onChange={(e) => setQty(e.target.value)} /></Field>
          <Field id="st-reason" label={t("items.reason")} error={errs.reason}><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <Button type="submit" disabled={!qty || correct.isPending}>{t("items.correct")}</Button>
        </form>
      )}
      <FormError message={correct.error && !Object.keys(errs).length ? correct.error.message : null} />
      <h3 className="font-medium">{t("items.movements")}</h3>
      <ul className="grid max-h-64 gap-1 overflow-y-auto text-sm">
        {moves.data?.map((m) => (
          <li key={m.id} className="flex justify-between gap-2 border-b py-1">
            <span>{formatDate(m.movement_date)} · {t(`items.kinds.${m.kind}`)}{m.reason && ` · ${m.reason}`}</span>
            <span className={Number(m.quantity) < 0 ? "text-destructive" : ""}>{formatQty(m.quantity)}</span>
          </li>
        ))}
        {moves.data?.length === 0 && <li className="text-muted-foreground">{t("common.none")}</li>}
      </ul>
    </div>
  );
}

export function ItemsPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const { hasRole } = useAuth();
  const canWrite = hasRole("admin", "boekhouder", "medewerker");
  const canCorrect = hasRole("admin", "boekhouder");
  const [q, setQ] = useState("");
  const [inactive, setInactive] = useState(false);
  const [low, setLow] = useState(false);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Item | "new" | null>(null);
  const [stockOf, setStockOf] = useState<Item | null>(null);
  const dq = useDebounced(q);
  const params = new URLSearchParams({ page: String(page), page_size: "50" });
  if (dq) params.set("q", dq);
  params.set("active", inactive ? "" : "true");
  if (low) params.set("low_stock", "true");
  const list = useQuery({ queryKey: ["items", params.toString()], queryFn: () => api<Page<Item>>(`/items?${params}`) });
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / list.data.page_size)) : 1;
  const refresh = () => qc.invalidateQueries({ queryKey: ["items"] });

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("items.title")}</h1>
        {canWrite && <Button onClick={() => setEditing("new")}><Plus /> {t("items.new")}</Button>}
      </div>
      <div className="grid gap-3 md:grid-cols-[2fr_auto_auto] md:items-center">
        <Input type="search" aria-label={t("common.search")} placeholder={t("items.search")} value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Checkbox id="it-f-inactive" label={t("relations.inactiveToo")} checked={inactive} onChange={(v) => { setInactive(v); setPage(1); }} />
        <Checkbox id="it-f-low" label={t("items.lowOnly")} checked={low} onChange={(v) => { setLow(v); setPage(1); }} />
      </div>
      {list.data?.items.length === 0 && <p className="text-muted-foreground">{t("items.none")}</p>}
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left"><tr>
            <th className="p-3 font-medium">{t("items.sku")}</th><th className="p-3 font-medium">{t("items.name")}</th>
            <th className="p-3 text-right font-medium">{t("items.salesPrice")}</th><th className="hidden p-3 font-medium sm:table-cell">{t("items.vatCode")}</th>
            <th className="p-3 text-right font-medium">{t("items.stock")}</th><th className="p-3"><span className="sr-only">{t("common.actions")}</span></th>
          </tr></thead>
          <tbody>
            {list.data?.items.map((it) => (
              <tr key={it.id} className="border-t">
                <td className="p-3 font-mono text-xs">{it.sku}</td>
                <td className="p-3">{it.name}{!it.is_active && <span className="ml-2"><Badge tone="warning">{t("users.inactive")}</Badge></span>}</td>
                <td className="p-3 text-right tabular-nums">{formatMoney(it.sales_price)}</td>
                <td className="hidden p-3 sm:table-cell">{it.vat_code}</td>
                <td className="p-3 text-right">
                  {it.track_stock ? (
                    <button className="tabular-nums text-primary hover:underline" onClick={() => setStockOf(it)}>
                      {formatQty(it.stock_quantity)}{it.low_stock && <span className="ml-2"><Badge tone="destructive">{t("items.lowStock")}</Badge></span>}
                    </button>
                  ) : t("common.none")}
                </td>
                <td className="p-3 text-right">
                  {canWrite && <Button variant="ghost" size="icon" aria-label={`${t("common.edit")} ${it.name}`} onClick={() => setEditing(it)}><Pencil /></Button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="flex items-center justify-between">
          <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t("common.previous")}</Button>
          <span className="text-sm text-muted-foreground">{t("common.page", { page, pages })}</span>
          <Button variant="outline" disabled={page >= pages} onClick={() => setPage(page + 1)}>{t("common.next")}</Button>
        </div>
      )}
      <Dialog open={editing !== null} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent className="max-w-2xl" title={editing === "new" ? t("items.new") : t("items.edit")}>
          {editing !== null && <ItemForm item={editing === "new" ? null : editing} onDone={() => { setEditing(null); refresh(); }} />}
        </DialogContent>
      </Dialog>
      <Dialog open={stockOf !== null} onOpenChange={(o) => !o && setStockOf(null)}>
        <DialogContent title={`${t("items.stock")}: ${stockOf?.name ?? ""}`}>
          {stockOf && <StockPanel item={stockOf} canCorrect={canCorrect}
            onDone={async () => { refresh(); const fresh = await api<Item>(`/items/${stockOf.id}`); setStockOf(fresh); }} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
