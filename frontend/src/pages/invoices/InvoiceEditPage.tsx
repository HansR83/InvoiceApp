import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Autocomplete } from "@/components/ui/autocomplete";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DateInput } from "@/components/ui/date-input";
import { Field, FormError } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useDebounced } from "@/hooks/useDebounced";
import {
  api, fieldErrors, type CalcResult, type Invoice, type InvoiceTemplate, type Item, type Page, type Relation,
  type RelationListItem, type VatRate,
} from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { fromDecimal, toDecimal } from "@/pages/items/ItemsPage";

interface LineState {
  key: number; item_id: number | null; item_label: string; item_vat: string | null; description: string; quantity: string;
  unit: string; unit_price: string; discount_percentage: string; vat_code: string; revenue_account_id: number | null;
  suggestion: string | null;
}
let nextKey = 1;
const newLine = (vat = "HOOG"): LineState => ({ key: nextKey++, item_id: null, item_label: "", item_vat: null, description: "",
  quantity: "1", unit: "stuk", unit_price: "", discount_percentage: "", vat_code: vat, revenue_account_id: null, suggestion: null });

const today = () => new Date().toISOString().slice(0, 10);
const isNum = (s: string) => /^-?\d+(\.\d+)?$/.test(toDecimal(s));

async function suggest(rel: Relation | RelationListItem, itemVat: string): Promise<string> {
  const r = await api<{ vat_code: string }>("/vat/suggest", { method: "POST", json: {
    customer_type: rel.customer_type, item_vat_code: itemVat, country: rel.country,
    has_valid_vat_id: "vies_valid" in rel ? rel.vies_valid !== false && !!rel.vat_number : !!rel.vat_number,
  } });
  return r.vat_code;
}

export function InvoiceEditPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const [sp] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const existing = useQuery({ queryKey: ["invoice", id], queryFn: () => api<Invoice>(`/invoices/${id}`), enabled: !!id });
  const templates = useQuery({ queryKey: ["invoice-templates"], queryFn: () => api<InvoiceTemplate[]>("/invoice-templates") });

  const [relation, setRelation] = useState<Relation | null>(null);
  const [relText, setRelText] = useState("");
  const [invoiceDate, setInvoiceDate] = useState<string | null>(today());
  const [supplyDate, setSupplyDate] = useState<string | null>(null);
  const [term, setTerm] = useState("");
  const [reference, setReference] = useState("");
  const [intro, setIntro] = useState("");
  const [footer, setFooter] = useState("");
  const [templateId, setTemplateId] = useState<number | null>(null);
  const [lines, setLines] = useState<LineState[]>([newLine()]);
  const [loaded, setLoaded] = useState(!id);

  const loadRelation = async (rid: number) => {
    const r = await api<Relation>(`/relations/${rid}`);
    setRelation(r); setRelText(r.name);
    return r;
  };

  useEffect(() => {
    const rid = sp.get("relatie");
    if (!id && rid) void loadRelation(Number(rid));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const inv = existing.data;
    if (!inv || loaded) return;
    if (inv.status !== "concept") { nav(`/facturen/${inv.id}`, { replace: true }); return; }
    void loadRelation(inv.relation_id);
    setInvoiceDate(inv.invoice_date); setSupplyDate(inv.supply_date); setTerm(String(inv.payment_term_days));
    setReference(inv.reference); setIntro(inv.intro_text); setFooter(inv.footer_text); setTemplateId(inv.template_id);
    setLines(inv.lines.length ? inv.lines.map((l) => ({
      key: nextKey++, item_id: l.item_id, item_label: "", item_vat: null, description: l.description,
      quantity: fromDecimal(String(Number(l.quantity))), unit: l.unit, unit_price: fromDecimal(l.unit_price),
      discount_percentage: Number(l.discount_percentage) ? fromDecimal(String(Number(l.discount_percentage))) : "",
      vat_code: l.vat_code, revenue_account_id: l.revenue_account_id, suggestion: null,
    })) : [newLine()]);
    setLoaded(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [existing.data]);

  const rates = useQuery({ queryKey: ["vat-rates", invoiceDate], queryFn: () => api<VatRate[]>(`/vat-rates?on=${invoiceDate ?? today()}`) });

  // Live totals with the same engine the backend uses at finalization (no client-side money maths).
  const calcLines = lines.filter((l) => isNum(l.quantity) && isNum(l.unit_price) && (!l.discount_percentage || isNum(l.discount_percentage)))
    .map((l) => ({ quantity: toDecimal(l.quantity), unit_price: toDecimal(l.unit_price), vat_code: l.vat_code,
      discount_percentage: l.discount_percentage ? toDecimal(l.discount_percentage) : "0" }));
  const calcKey = useDebounced(JSON.stringify({ date: supplyDate ?? invoiceDate ?? today(), lines: calcLines }), 300);
  const calc = useQuery({
    queryKey: ["calc", calcKey],
    queryFn: () => api<CalcResult>("/vat/calculate", { method: "POST", json: JSON.parse(calcKey) }),
    placeholderData: (prev) => prev,
  });
  const lineTotals = useMemo(() => {
    const map = new Map<number, string>();
    let i = 0;
    for (const l of lines) {
      if (isNum(l.quantity) && isNum(l.unit_price) && (!l.discount_percentage || isNum(l.discount_percentage))) {
        const r = calc.data?.lines[i++];
        if (r) map.set(l.key, r.net);
      }
    }
    return map;
  }, [calc.data, lines]);

  const update = (key: number, patch: Partial<LineState>) => setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));

  const pickItem = async (key: number, item: Item) => {
    update(key, { item_id: item.id, item_label: `${item.sku} ${item.name}`, item_vat: item.vat_code, description: item.description || item.name,
      unit: item.unit, unit_price: fromDecimal(item.sales_price), vat_code: item.vat_code, revenue_account_id: item.revenue_account_id });
    if (relation) {
      const code = await suggest(relation, item.vat_code);
      update(key, { vat_code: code, suggestion: code });
    }
  };

  const pickRelation = async (r: RelationListItem) => {
    const full = await loadRelation(r.id);
    if (full.payment_term_days !== null && !term) setTerm(String(full.payment_term_days));
    // Re-suggest VAT for lines that came from an item, now that the customer type is known.
    // Only vat_code/suggestion are merged back by key, so edits made while this runs are kept.
    const suggestions = await Promise.all(lines.map(async (l) => {
      const base = l.item_vat ?? (["HOOG", "LAAG", "NUL"].includes(l.vat_code) ? l.vat_code : null);
      return [l.key, base ? await suggest(full, base) : null] as const;
    }));
    const byKey = new Map(suggestions);
    setLines((ls) => ls.map((l) => {
      const code = byKey.get(l.key);
      return code ? { ...l, vat_code: code, suggestion: code } : l;
    }));
  };

  const save = useMutation({
    mutationFn: () => {
      const body = {
        relation_id: relation?.id, invoice_date: invoiceDate, supply_date: supplyDate,
        payment_term_days: term.trim() === "" ? null : Number(term), reference, intro_text: intro, footer_text: footer, template_id: templateId,
        lines: lines.filter((l) => l.description.trim() || l.unit_price.trim()).map((l) => ({
          item_id: l.item_id, description: l.description, quantity: toDecimal(l.quantity), unit: l.unit || "stuk",
          unit_price: toDecimal(l.unit_price), discount_percentage: l.discount_percentage ? toDecimal(l.discount_percentage) : "0",
          vat_code: l.vat_code, revenue_account_id: l.revenue_account_id,
        })),
      };
      if (!relation) throw new Error(t("invoices.customerRequired"));
      return id ? api<Invoice>(`/invoices/${id}`, { method: "PUT", json: body }) : api<Invoice>("/invoices", { method: "POST", json: body });
    },
    onSuccess: (inv) => {
      qc.invalidateQueries({ queryKey: ["invoices"] });
      qc.setQueryData(["invoice", String(inv.id)], inv);
      nav(`/facturen/${inv.id}`);
    },
  });
  const errs = fieldErrors(save.error);
  const lineErr = (i: number, f: string) => errs[`lines.${i}.${f}`];

  if (id && !loaded) return <p>{t("common.loading")}</p>;
  const isCredit = existing.data?.kind === "credit";

  return (
    <form className="grid gap-6" noValidate onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <h1 className="text-2xl font-semibold">
        {isCredit ? t("invoices.creditOf", { number: existing.data?.credited_invoice_number }) : id ? t("invoices.edit") : t("invoices.new")}
      </h1>
      <FormError message={save.error ? (Object.keys(errs).length ? t("common.checkFields") : save.error.message) : null} />
      <Card>
        <CardContent className="grid gap-4 pt-6 md:grid-cols-2">
          <Field id="inv-rel" label={t("invoices.customer")} error={errs.relation_id}>
            <Autocomplete<RelationListItem>
              id="inv-rel" value={relText} onTextChange={(v) => { setRelText(v); if (relation && v !== relation.name) setRelation(null); }}
              queryKey="rel-search" placeholder={t("invoices.customerSearch")}
              fetcher={async (q) => (await api<Page<RelationListItem>>(`/relations?q=${encodeURIComponent(q)}&role=customer&active=true&page_size=10`)).items}
              itemKey={(r) => r.id} onSelect={pickRelation}
              render={(r) => <><div className="font-medium">{r.name}</div><div className="text-xs text-muted-foreground">{[r.city, r.country, t(`relations.types.${r.customer_type}`)].filter(Boolean).join(" · ")}</div></>}
            />
          </Field>
          <Field id="inv-tpl" label={t("invoices.template")}>
            <Select value={templateId ?? ""} onChange={(e) => setTemplateId(e.target.value ? Number(e.target.value) : null)}>
              <option value="">{t("templates.default")}</option>
              {templates.data?.map((tp) => <option key={tp.id} value={tp.id}>{tp.name}{tp.is_default ? ` (${t("templates.default").toLowerCase()})` : ""}</option>)}
            </Select>
          </Field>
          <div className="grid grid-cols-3 gap-4 md:col-span-2">
            <Field id="inv-date" label={t("invoices.date")} error={errs.invoice_date}><DateInput value={invoiceDate} onChange={setInvoiceDate} /></Field>
            <Field id="inv-supply" label={t("invoices.supplyDate")} error={errs.supply_date}><DateInput value={supplyDate} onChange={setSupplyDate} /></Field>
            <Field id="inv-term" label={t("invoices.term")} error={errs.payment_term_days} hint={t("invoices.termHint")}>
              <Input inputMode="numeric" value={term} onChange={(e) => setTerm(e.target.value.replace(/\D/g, ""))} />
            </Field>
          </div>
          <Field id="inv-ref" label={t("invoices.reference")} error={errs.reference}><Input value={reference} onChange={(e) => setReference(e.target.value)} /></Field>
          <Field id="inv-intro" label={t("invoices.intro")} error={errs.intro_text}><Textarea rows={2} value={intro} onChange={(e) => setIntro(e.target.value)} /></Field>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>{t("invoices.lines")}</CardTitle></CardHeader>
        <CardContent className="grid gap-4">
          {lines.map((l, i) => (
            <fieldset key={l.key} className="grid grid-cols-2 gap-3 rounded-md border p-3 md:grid-cols-6 md:items-start" aria-label={`Regel ${i + 1}`}>
              <div className="col-span-2 grid gap-1.5">
                <Label htmlFor={`l-item-${l.key}`}>{t("invoices.l.item")}</Label>
                <Autocomplete<Item>
                  id={`l-item-${l.key}`} value={l.item_label} placeholder={t("invoices.itemSearch")}
                  onTextChange={(v) => update(l.key, { item_label: v, ...(v ? {} : { item_id: null, item_vat: null }) })}
                  queryKey="item-search" fetcher={(q) => api<Item[]>(`/items/search?q=${encodeURIComponent(q)}`)}
                  itemKey={(it) => it.id} onSelect={(it) => pickItem(l.key, it)}
                  render={(it) => <><div><span className="font-mono text-xs">{it.sku}</span> {it.name}</div><div className="text-xs text-muted-foreground">{formatMoney(it.sales_price)} · {it.vat_code}</div></>}
                />
              </div>
              <div className="col-span-2 grid gap-1.5 md:col-span-4">
                <Label htmlFor={`l-desc-${l.key}`}>{t("invoices.l.description")}</Label>
                <Textarea id={`l-desc-${l.key}`} rows={2} className="min-h-10" value={l.description} aria-invalid={lineErr(i, "description") ? true : undefined}
                          onChange={(e) => update(l.key, { description: e.target.value })} />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor={`l-qty-${l.key}`}>{t("invoices.l.quantity")}</Label>
                <Input id={`l-qty-${l.key}`} inputMode="decimal" className="text-right" value={l.quantity} aria-invalid={lineErr(i, "quantity") || !isNum(l.quantity) ? true : undefined}
                       onChange={(e) => update(l.key, { quantity: e.target.value })} />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor={`l-unit-${l.key}`}>{t("invoices.l.unit")}</Label>
                <Input id={`l-unit-${l.key}`} value={l.unit} onChange={(e) => update(l.key, { unit: e.target.value })} />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor={`l-price-${l.key}`}>{t("invoices.l.price")}</Label>
                <Input id={`l-price-${l.key}`} inputMode="decimal" className="text-right" value={l.unit_price}
                       aria-invalid={lineErr(i, "unit_price") || (l.unit_price !== "" && !isNum(l.unit_price)) ? true : undefined}
                       onChange={(e) => update(l.key, { unit_price: e.target.value })} />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor={`l-disc-${l.key}`}>{t("invoices.l.discount")}</Label>
                <Input id={`l-disc-${l.key}`} inputMode="decimal" className="text-right" value={l.discount_percentage} placeholder="0"
                       onChange={(e) => update(l.key, { discount_percentage: e.target.value })} />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor={`l-vat-${l.key}`}>{t("invoices.l.vatCode")}</Label>
                <Select id={`l-vat-${l.key}`} value={l.vat_code} onChange={(e) => update(l.key, { vat_code: e.target.value })}>
                  {rates.data?.map((r) => <option key={r.id} value={r.code}>{r.code} ({fromDecimal(String(Number(r.percentage)))}%)</option>)}
                  {rates.data && !rates.data.some((r) => r.code === l.vat_code) && <option value={l.vat_code}>{l.vat_code}</option>}
                </Select>
                {l.suggestion && l.suggestion !== l.vat_code && (
                  <button type="button" className="text-left text-xs text-primary hover:underline" onClick={() => update(l.key, { vat_code: l.suggestion! })}>
                    {t("invoices.suggested", { code: l.suggestion })}
                  </button>
                )}
              </div>
              <div className="grid gap-1.5">
                <span className="text-sm font-medium">{t("invoices.l.net")}</span>
                <div className="flex h-10 items-center justify-end gap-1 text-sm tabular-nums">
                  <span>{formatMoney(lineTotals.get(l.key))}</span>
                  <Button type="button" variant="ghost" size="icon" aria-label={`${t("invoices.removeLine")} ${i + 1}`} disabled={lines.length === 1}
                          onClick={() => setLines(lines.filter((x) => x.key !== l.key))}><Trash2 /></Button>
                </div>
              </div>
              {Object.entries(errs).filter(([k]) => k.startsWith(`lines.${i}.`)).map(([k, m]) => (
                <p key={k} className="col-span-2 text-sm text-destructive md:col-span-6" role="alert">{m}</p>
              ))}
            </fieldset>
          ))}
          <div><Button type="button" variant="outline" onClick={() => setLines([...lines, newLine(lines[lines.length - 1]?.vat_code)])}><Plus /> {t("invoices.addLine")}</Button></div>

          <dl className="ml-auto grid w-full max-w-sm gap-1 text-sm" aria-live="polite">
            <div className="flex justify-between"><dt>{t("invoices.net")}</dt><dd className="tabular-nums">{formatMoney(calc.data?.net ?? "0")}</dd></div>
            {calc.data?.per_rate.map((r) => (
              <div key={r.code} className="flex justify-between text-muted-foreground">
                <dt>{t("invoices.vat")} {r.code} {fromDecimal(String(Number(r.percentage)))}% {t("invoices.over")} {formatMoney(r.net)}</dt><dd className="tabular-nums">{formatMoney(r.vat)}</dd>
              </div>
            ))}
            <div className="flex justify-between border-t pt-1 font-semibold"><dt>{t("invoices.gross")}</dt><dd className="tabular-nums">{formatMoney(calc.data?.gross ?? "0")}</dd></div>
            {calc.data?.invoice_texts.map((tx) => <p key={tx} className="text-xs text-muted-foreground">{tx}</p>)}
          </dl>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="pt-6">
          <Field id="inv-footer" label={t("invoices.footer")} error={errs.footer_text}><Textarea rows={2} value={footer} onChange={(e) => setFooter(e.target.value)} /></Field>
        </CardContent>
      </Card>

      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="outline" onClick={() => nav(id ? `/facturen/${id}` : "/facturen")}>{t("common.cancel")}</Button>
        <Button type="submit" disabled={save.isPending}>{t("invoices.saveConcept")}</Button>
      </div>
    </form>
  );
}
