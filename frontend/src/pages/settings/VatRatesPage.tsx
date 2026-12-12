import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarX, Plus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DateInput } from "@/components/ui/date-input";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, FormError } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/textarea";
import { api, fieldErrors, type VatKind, type VatRate } from "@/lib/api";
import { formatDate } from "@/lib/format";

const KINDS: VatKind[] = ["standard", "zero", "exempt", "reverse_nl", "icp", "export"];
const today = new Date().toISOString().slice(0, 10);

function status(r: VatRate): { label: string; tone: "success" | "default" | "warning" } {
  if (!r.is_active) return { label: "inactive", tone: "default" };
  if (r.valid_from > today) return { label: "future", tone: "warning" };
  if (r.valid_to && r.valid_to < today) return { label: "expired", tone: "default" };
  return { label: "current", tone: "success" };
}

function NewRate({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const [f, setF] = useState({ code: "", description: "", kind: "standard" as VatKind, percentage: "", valid_from: null as string | null,
    valid_to: null as string | null, sales_rubriek: "", purchase_rubriek: "", invoice_text: "", requires_customer_vat_id: false });
  const m = useMutation({
    mutationFn: () => api("/vat-rates", { method: "POST", json: { ...f, code: f.code.toUpperCase(), sales_rubriek: f.sales_rubriek || null,
      purchase_rubriek: f.purchase_rubriek || null, invoice_text: f.invoice_text || null, percentage: f.percentage.replace(",", ".") } }),
    onSuccess: onDone,
  });
  const e = fieldErrors(m.error);
  return (
    <form className="grid gap-3" noValidate onSubmit={(ev) => { ev.preventDefault(); m.mutate(); }}>
      <FormError message={m.error && !Object.keys(e).length ? m.error.message : e[""]} />
      <div className="grid grid-cols-2 gap-3">
        <Field id="v-code" label={t("vat.code")} error={e.code}><Input value={f.code} onChange={(x) => setF({ ...f, code: x.target.value })} /></Field>
        <Field id="v-pct" label={t("vat.percentage")} error={e.percentage}><Input inputMode="decimal" value={f.percentage} onChange={(x) => setF({ ...f, percentage: x.target.value })} /></Field>
      </div>
      <Field id="v-desc" label={t("vat.description")} error={e.description}><Input value={f.description} onChange={(x) => setF({ ...f, description: x.target.value })} /></Field>
      <Field id="v-kind" label={t("vat.kind")}>
        <Select value={f.kind} onChange={(x) => setF({ ...f, kind: x.target.value as VatKind })}>
          {KINDS.map((k) => <option key={k} value={k}>{t(`vat.kinds.${k}`)}</option>)}
        </Select>
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field id="v-from" label={t("vat.validFrom")} error={e.valid_from}><DateInput value={f.valid_from} onChange={(v) => setF({ ...f, valid_from: v })} /></Field>
        <Field id="v-to" label={t("vat.validTo")} error={e.valid_to}><DateInput value={f.valid_to} onChange={(v) => setF({ ...f, valid_to: v })} /></Field>
        <Field id="v-sr" label={t("vat.salesRubriek")} error={e.sales_rubriek}><Input placeholder="1a" value={f.sales_rubriek} onChange={(x) => setF({ ...f, sales_rubriek: x.target.value })} /></Field>
        <Field id="v-pr" label={t("vat.purchaseRubriek")} error={e.purchase_rubriek}><Input placeholder="2a" value={f.purchase_rubriek} onChange={(x) => setF({ ...f, purchase_rubriek: x.target.value })} /></Field>
      </div>
      <Field id="v-text" label={t("vat.invoiceText")}><Input value={f.invoice_text} onChange={(x) => setF({ ...f, invoice_text: x.target.value })} /></Field>
      <Checkbox id="v-req" label={t("vat.requiresVatId")} checked={f.requires_customer_vat_id} onChange={(v) => setF({ ...f, requires_customer_vat_id: v })} />
      <Button type="submit" disabled={m.isPending}>{t("common.save")}</Button>
    </form>
  );
}

function EndRate({ rate, onDone }: { rate: VatRate; onDone: () => void }) {
  const { t } = useTranslation();
  const [to, setTo] = useState<string | null>(rate.valid_to);
  const m = useMutation({ mutationFn: () => api(`/vat-rates/${rate.id}`, { method: "PATCH", json: { valid_to: to } }), onSuccess: onDone });
  return (
    <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
      <FormError message={m.error?.message} />
      <Field id="end-to" label={t("vat.validTo")}><DateInput value={to} onChange={setTo} /></Field>
      <Button type="submit" disabled={m.isPending}>{t("common.save")}</Button>
    </form>
  );
}

export function VatRatesPage() {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const canEdit = hasRole("admin");
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["vat-rates"], queryFn: () => api<VatRate[]>("/vat-rates") });
  const [creating, setCreating] = useState(false);
  const [ending, setEnding] = useState<VatRate | null>(null);
  const done = () => { setCreating(false); setEnding(null); qc.invalidateQueries({ queryKey: ["vat-rates"] }); };
  const pct = (r: VatRate) => r.kind === "standard" || r.kind === "zero" ? `${r.percentage.replace(".", ",")}%` : t(`vat.kinds.${r.kind}`);

  return (
    <div className="grid gap-4">
      <p className="rounded-md border border-warning/40 bg-warning/10 p-3 text-sm">{t("vat.hint")}</p>
      {canEdit && <Button className="w-fit" onClick={() => setCreating(true)}><Plus /> {t("vat.newRate")}</Button>}
      <div className="hidden overflow-x-auto rounded-lg border md:block">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left"><tr>
            {["code", "description", "percentage", "validFrom", "validTo", "salesRubriek", "purchaseRubriek", "invoiceText"].map((k) =>
              <th key={k} className="p-3 font-medium">{t(`vat.${k}`)}</th>)}
            <th className="p-3"><span className="sr-only">{t("common.actions")}</span></th>
          </tr></thead>
          <tbody>
            {q.data?.map((r) => {
              const s = status(r);
              return (
                <tr key={r.id} className="border-t">
                  <td className="p-3 font-mono">{r.code} <Badge tone={s.tone}>{t(`vat.${s.label}`)}</Badge></td>
                  <td className="p-3">{r.description}</td>
                  <td className="p-3">{pct(r)}</td>
                  <td className="p-3">{formatDate(r.valid_from)}</td>
                  <td className="p-3">{formatDate(r.valid_to) || t("common.none")}</td>
                  <td className="p-3">{r.sales_rubriek ?? t("common.none")}</td>
                  <td className="p-3">{r.purchase_rubriek ?? t("common.none")}</td>
                  <td className="p-3 text-xs">{r.invoice_text}</td>
                  <td className="p-3">{canEdit && <Button variant="ghost" size="sm" aria-label={`${t("vat.endRate")} ${r.code}`} onClick={() => setEnding(r)}><CalendarX /></Button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <ul className="grid gap-3 md:hidden">
        {q.data?.map((r) => (
          <li key={r.id} className="rounded-lg border bg-card p-4 text-sm">
            <div className="flex items-center justify-between"><span className="font-mono font-medium">{r.code}</span><Badge tone={status(r).tone}>{t(`vat.${status(r).label}`)}</Badge></div>
            <div>{r.description} · {pct(r)}</div>
            <div className="text-muted-foreground">{formatDate(r.valid_from)} – {formatDate(r.valid_to) || "…"} · {t("vat.salesRubriek")} {r.sales_rubriek ?? "—"}</div>
            {canEdit && <Button variant="outline" size="sm" className="mt-2" onClick={() => setEnding(r)}>{t("vat.endRate")}</Button>}
          </li>
        ))}
      </ul>
      <Dialog open={creating} onOpenChange={setCreating}><DialogContent title={t("vat.newRate")}><NewRate onDone={done} /></DialogContent></Dialog>
      <Dialog open={!!ending} onOpenChange={(o) => !o && setEnding(null)}>
        <DialogContent title={t("vat.endRate")} description={ending ? `${ending.code} ${ending.description}` : undefined}>{ending && <EndRate rate={ending} onDone={done} />}</DialogContent>
      </Dialog>
    </div>
  );
}
