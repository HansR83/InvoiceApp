import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Paperclip, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Autocomplete } from "@/components/ui/autocomplete";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DateInput } from "@/components/ui/date-input";
import { Field, FormError } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, fieldErrors, upload, type Item, type LedgerAccount, type Page, type Purchase, type RelationListItem, type VatRate } from "@/lib/api";
import { centsToDecimal, toCents, vatCents } from "@/lib/cents";
import { formatMoney } from "@/lib/format";
import { fromDecimal, toDecimal } from "@/pages/items/ItemsPage";
import { DocumentPreview } from "./DocumentPreview";

const REVERSE = ["reverse_nl", "icp", "export"];
const BLOCKED_ROLES = ["debtors", "creditors", "vat_receivable", "vat_payable_high", "vat_payable_low", "vat_payable_reverse", "vat_payable_other", "bank", "cash"];
const ACCEPT = "application/pdf,image/png,image/jpeg,image/webp";

interface LineState {
  key: number; description: string; net: string; vat_code: string; reverse_rate_code: string; vat_override: string;
  account_id: number | null; item_id: number | null; item_label: string; quantity: string;
}
let nextKey = 1;
const newLine = (vat = "HOOG", account: number | null = null): LineState => ({ key: nextKey++, description: "", net: "", vat_code: vat,
  reverse_rate_code: "HOOG", vat_override: "", account_id: account, item_id: null, item_label: "", quantity: "" });
const today = () => new Date().toISOString().slice(0, 10);

export function PurchaseEditPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const [sp] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const existing = useQuery({ queryKey: ["purchase", id], queryFn: () => api<Purchase>(`/purchase-invoices/${id}`), enabled: !!id });
  const accounts = useQuery({ queryKey: ["ledger-accounts"], queryFn: () => api<LedgerAccount[]>("/ledger-accounts") });

  const [supplier, setSupplier] = useState<{ id: number; name: string } | null>(null);
  const [supText, setSupText] = useState("");
  const [number, setNumber] = useState("");
  const [invoiceDate, setInvoiceDate] = useState<string | null>(today());
  const [dueDate, setDueDate] = useState<string | null>(null);
  const [description, setDescription] = useState("");
  const [lines, setLines] = useState<LineState[]>([newLine()]);
  const [file, setFile] = useState<File | null>(null);
  const [loaded, setLoaded] = useState(!id);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const rid = sp.get("relatie");
    if (!id && rid) void api<RelationListItem>(`/relations/${rid}`).then((r) => { setSupplier(r); setSupText(r.name); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const inv = existing.data;
    if (!inv || loaded) return;
    if (inv.status !== "concept") { nav(`/inkoop/${inv.id}`, { replace: true }); return; }
    setSupplier({ id: inv.relation_id, name: inv.relation_name }); setSupText(inv.relation_name);
    setNumber(inv.supplier_invoice_number); setInvoiceDate(inv.invoice_date); setDueDate(inv.due_date); setDescription(inv.description);
    setLines(inv.lines.length ? inv.lines.map((l) => ({
      key: nextKey++, description: l.description, net: fromDecimal(l.net_amount), vat_code: l.vat_code,
      reverse_rate_code: l.reverse_rate_code ?? "HOOG", vat_override: l.vat_override ? fromDecimal(l.vat_amount) : "",
      account_id: l.account_id, item_id: l.item_id, item_label: l.item_id ? `#${l.item_id}` : "", quantity: l.quantity ? fromDecimal(String(Number(l.quantity))) : "",
    })) : [newLine()]);
    setLoaded(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [existing.data]);

  const rates = useQuery({ queryKey: ["vat-rates", invoiceDate], queryFn: () => api<VatRate[]>(`/vat-rates?on=${invoiceDate ?? today()}`) });
  const rateBy = new Map(rates.data?.map((r) => [r.code, r]));
  const baseRates = rates.data?.filter((r) => r.kind === "standard") ?? [];
  const usable = accounts.data?.filter((a) => a.is_active && a.account_type !== "revenue" && !BLOCKED_ROLES.includes(a.system_role ?? "")) ?? [];
  const groups = (["expense", "asset", "liability", "equity"] as const).map((g) => [g, usable.filter((a) => a.account_type === g)] as const).filter(([, a]) => a.length);

  // Preview of the totals in exact integer cents; the server recalculates when saving.
  const calc = lines.map((l) => {
    const net = toCents(toDecimal(l.net));
    const rate = rateBy.get(l.vat_code);
    if (net === null || !rate) return null;
    const reverse = REVERSE.includes(rate.kind);
    const pct = reverse ? rateBy.get(l.reverse_rate_code)?.percentage ?? "0" : rate.percentage;
    const override = l.vat_override.trim() ? toCents(toDecimal(l.vat_override)) : null;
    const vat = rate.kind === "exempt" ? 0 : override ?? vatCents(net, pct);
    return { net, vat, reverse };
  });
  const sum = (f: (c: { net: number; vat: number; reverse: boolean }) => number) => calc.reduce((s, c) => s + (c ? f(c) : 0), 0);
  const totNet = sum((c) => c.net), totVat = sum((c) => (c.reverse ? 0 : c.vat)), totRev = sum((c) => (c.reverse ? c.vat : 0));

  const update = (key: number, patch: Partial<LineState>) => setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));

  const save = useMutation({
    mutationFn: async () => {
      if (!supplier) throw new Error(t("purchases.supplierRequired"));
      const body = {
        relation_id: supplier.id, supplier_invoice_number: number, invoice_date: invoiceDate, due_date: dueDate, description,
        lines: lines.filter((l) => l.description.trim() || l.net.trim()).map((l) => ({
          description: l.description, net_amount: toDecimal(l.net), vat_code: l.vat_code,
          reverse_rate_code: REVERSE.includes(rateBy.get(l.vat_code)?.kind ?? "") ? l.reverse_rate_code : null,
          vat_amount: l.vat_override.trim() ? toDecimal(l.vat_override) : null, account_id: l.account_id ?? 0,
          item_id: l.item_id, quantity: l.item_id && l.quantity.trim() ? toDecimal(l.quantity) : null,
        })),
      };
      let inv = id ? await api<Purchase>(`/purchase-invoices/${id}`, { method: "PUT", json: body })
                   : await api<Purchase>("/purchase-invoices", { method: "POST", json: body });
      if (file) inv = await upload<Purchase>(`/purchase-invoices/${inv.id}/document`, file);
      return inv;
    },
    onSuccess: (inv) => {
      qc.invalidateQueries({ queryKey: ["purchases"] });
      qc.setQueryData(["purchase", String(inv.id)], inv);
      nav(`/inkoop/${inv.id}`);
    },
  });
  const errs = fieldErrors(save.error);

  if (id && !loaded) return <p>{t("common.loading")}</p>;
  const pickFile = (f: File | undefined) => { if (f) setFile(f); };

  return (
    <form className="grid gap-6" noValidate onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <h1 className="text-2xl font-semibold">{id ? t("purchases.edit") : t("purchases.new")}</h1>
      <FormError message={save.error ? (Object.keys(errs).length ? t("common.checkFields") : save.error.message) : null} />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="grid content-start gap-6">
          <Card>
            <CardContent className="grid gap-4 pt-6 md:grid-cols-2">
              <Field id="pi-rel" label={t("purchases.supplier")} error={errs.relation_id}>
                <Autocomplete<RelationListItem>
                  id="pi-rel" value={supText} onTextChange={(v) => { setSupText(v); if (supplier && v !== supplier.name) setSupplier(null); }}
                  queryKey="supplier-search" placeholder={t("purchases.supplierSearch")}
                  fetcher={async (q) => (await api<Page<RelationListItem>>(`/relations?q=${encodeURIComponent(q)}&role=supplier&active=true&page_size=10`)).items}
                  itemKey={(r) => r.id} onSelect={(r) => { setSupplier(r); setSupText(r.name); }}
                  render={(r) => <><div className="font-medium">{r.name}</div><div className="text-xs text-muted-foreground">{[r.city, r.country].filter(Boolean).join(" · ")}</div></>}
                />
              </Field>
              <Field id="pi-number" label={t("purchases.number")} error={errs.supplier_invoice_number}><Input value={number} onChange={(e) => setNumber(e.target.value)} /></Field>
              <Field id="pi-date" label={t("purchases.date")} error={errs.invoice_date}><DateInput value={invoiceDate} onChange={setInvoiceDate} /></Field>
              <Field id="pi-due" label={t("purchases.due")} error={errs.due_date} hint={t("purchases.dueHint")}><DateInput value={dueDate} onChange={setDueDate} /></Field>
              <div className="md:col-span-2">
                <Field id="pi-desc" label={t("purchases.description")} error={errs.description}><Input value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>{t("purchases.lines")}</CardTitle><p className="text-sm text-muted-foreground">{t("purchases.creditHint")}</p></CardHeader>
            <CardContent className="grid gap-4">
              {lines.map((l, i) => {
                const kind = rateBy.get(l.vat_code)?.kind;
                const isReverse = REVERSE.includes(kind ?? "");
                const c = calc[i];
                return (
                  <fieldset key={l.key} className="grid grid-cols-2 gap-3 rounded-md border p-3 md:grid-cols-4" aria-label={`Regel ${i + 1}`}>
                    <div className="col-span-2 grid gap-1.5">
                      <Label htmlFor={`pl-desc-${l.key}`}>{t("purchases.l.description")}</Label>
                      <Input id={`pl-desc-${l.key}`} value={l.description} onChange={(e) => update(l.key, { description: e.target.value })} />
                    </div>
                    <div className="col-span-2 grid gap-1.5">
                      <Label htmlFor={`pl-acc-${l.key}`}>{t("purchases.l.account")}</Label>
                      <Select id={`pl-acc-${l.key}`} value={l.account_id ?? ""} aria-invalid={errs[`lines.${i}.account_id`] ? true : undefined}
                              onChange={(e) => update(l.key, { account_id: e.target.value ? Number(e.target.value) : null })}>
                        <option value="">{t("purchases.lowAccount")}</option>
                        {groups.map(([g, accs]) => (
                          <optgroup key={g} label={t(`ledger.types.${g}`)}>
                            {accs.map((a) => <option key={a.id} value={a.id}>{a.code} {a.name}</option>)}
                          </optgroup>
                        ))}
                      </Select>
                    </div>
                    <div className="grid gap-1.5">
                      <Label htmlFor={`pl-net-${l.key}`}>{t("purchases.l.net")}</Label>
                      <Input id={`pl-net-${l.key}`} inputMode="decimal" className="text-right" value={l.net}
                             aria-invalid={l.net !== "" && toCents(toDecimal(l.net)) === null ? true : undefined}
                             onChange={(e) => update(l.key, { net: e.target.value })} />
                    </div>
                    <div className="grid gap-1.5">
                      <Label htmlFor={`pl-vat-${l.key}`}>{t("purchases.l.vatCode")}</Label>
                      <Select id={`pl-vat-${l.key}`} value={l.vat_code} onChange={(e) => update(l.key, { vat_code: e.target.value })}>
                        {rates.data?.map((r) => <option key={r.id} value={r.code} title={r.description}>{r.code} ({fromDecimal(String(Number(r.percentage)))}%)</option>)}
                        {rates.data && !rateBy.has(l.vat_code) && <option value={l.vat_code}>{l.vat_code}</option>}
                      </Select>
                    </div>
                    {isReverse ? (
                      <div className="grid gap-1.5">
                        <Label htmlFor={`pl-rev-${l.key}`}>{t("purchases.l.reverseRate")}</Label>
                        <Select id={`pl-rev-${l.key}`} value={l.reverse_rate_code} onChange={(e) => update(l.key, { reverse_rate_code: e.target.value })}>
                          {baseRates.map((r) => <option key={r.id} value={r.code}>{r.code} ({fromDecimal(String(Number(r.percentage)))}%)</option>)}
                        </Select>
                      </div>
                    ) : (
                      <div className="grid gap-1.5">
                        <Label htmlFor={`pl-ovr-${l.key}`}>{t("purchases.l.vatOverride")}</Label>
                        <Input id={`pl-ovr-${l.key}`} inputMode="decimal" className="text-right" value={l.vat_override} disabled={kind === "exempt"}
                               placeholder={t("purchases.auto")} title={t("purchases.vatOverrideHint")}
                               onChange={(e) => update(l.key, { vat_override: e.target.value })} />
                      </div>
                    )}
                    <div className="grid gap-1.5">
                      <span className="text-sm font-medium">{t("purchases.l.vat")}</span>
                      <div className="flex h-10 items-center justify-end gap-1 text-sm tabular-nums">
                        <span>{c ? formatMoney(centsToDecimal(c.vat)) : ""}</span>
                        <Button type="button" variant="ghost" size="icon" aria-label={`${t("purchases.removeLine")} ${i + 1}`} disabled={lines.length === 1}
                                onClick={() => setLines(lines.filter((x) => x.key !== l.key))}><Trash2 /></Button>
                      </div>
                    </div>
                    {isReverse && <p className="col-span-2 text-xs text-muted-foreground md:col-span-4">{t("purchases.reverseHint")}</p>}
                    <div className="col-span-2 grid gap-1.5 md:col-span-3">
                      <Label htmlFor={`pl-item-${l.key}`}>{t("purchases.l.item")}</Label>
                      <Autocomplete<Item>
                        id={`pl-item-${l.key}`} value={l.item_label} placeholder={t("invoices.itemSearch")}
                        onTextChange={(v) => update(l.key, { item_label: v, ...(v ? {} : { item_id: null, quantity: "" }) })}
                        queryKey="item-search" fetcher={(q) => api<Item[]>(`/items/search?q=${encodeURIComponent(q)}`)}
                        itemKey={(it) => it.id}
                        onSelect={(it) => update(l.key, { item_id: it.id, item_label: `${it.sku} ${it.name}`, description: l.description || it.name, quantity: l.quantity || "1" })}
                        render={(it) => <><div><span className="font-mono text-xs">{it.sku}</span> {it.name}</div><div className="text-xs text-muted-foreground">{formatMoney(it.purchase_price)}</div></>}
                      />
                    </div>
                    <div className="grid gap-1.5">
                      <Label htmlFor={`pl-qty-${l.key}`}>{t("purchases.l.quantity")}</Label>
                      <Input id={`pl-qty-${l.key}`} inputMode="decimal" className="text-right" value={l.quantity} disabled={!l.item_id}
                             onChange={(e) => update(l.key, { quantity: e.target.value })} />
                    </div>
                    {Object.entries(errs).filter(([k]) => k.startsWith(`lines.${i}.`)).map(([k, m]) => (
                      <p key={k} className="col-span-2 text-sm text-destructive md:col-span-4" role="alert">{m}</p>
                    ))}
                  </fieldset>
                );
              })}
              <div><Button type="button" variant="outline"
                onClick={() => { const last = lines[lines.length - 1]; setLines([...lines, newLine(last?.vat_code, last?.account_id ?? null)]); }}>
                <Plus /> {t("purchases.addLine")}</Button></div>
              <dl className="ml-auto grid w-full max-w-sm gap-1 text-sm" aria-live="polite">
                <div className="flex justify-between"><dt>{t("purchases.net")}</dt><dd className="tabular-nums">{formatMoney(centsToDecimal(totNet))}</dd></div>
                <div className="flex justify-between text-muted-foreground"><dt>{t("purchases.vat")}</dt><dd className="tabular-nums">{formatMoney(centsToDecimal(totVat))}</dd></div>
                {totRev !== 0 && <div className="flex justify-between text-muted-foreground"><dt>{t("purchases.reverseVat")}</dt><dd className="tabular-nums">{formatMoney(centsToDecimal(totRev))}</dd></div>}
                <div className="flex justify-between border-t pt-1 font-semibold"><dt>{t("purchases.gross")}</dt><dd className="tabular-nums">{formatMoney(centsToDecimal(totNet + totVat))}</dd></div>
              </dl>
            </CardContent>
          </Card>
        </div>

        <Card className="content-start self-start xl:sticky xl:top-4">
          <CardHeader><CardTitle>{t("purchases.document")}</CardTitle></CardHeader>
          <CardContent className="grid gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <input ref={fileInput} type="file" accept={ACCEPT} className="sr-only" id="pi-file" onChange={(e) => pickFile(e.target.files?.[0])} />
              <Button type="button" variant="outline" onClick={() => fileInput.current?.click()}>
                <Paperclip /> {file || existing.data?.document_id ? t("purchases.replace") : t("purchases.upload")}
              </Button>
              {file && <span className="truncate text-sm text-muted-foreground">{file.name}</span>}
            </div>
            <p className="text-xs text-muted-foreground">{t("purchases.docHint")}</p>
            <DocumentPreview file={file} invoiceId={existing.data?.id} mime={existing.data?.document_mime} version={existing.data?.document_id} />
          </CardContent>
        </Card>
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="outline" onClick={() => nav(id ? `/inkoop/${id}` : "/inkoop")}>{t("common.cancel")}</Button>
        <Button type="submit" disabled={save.isPending}>{t("purchases.saveConcept")}</Button>
      </div>
    </form>
  );
}
