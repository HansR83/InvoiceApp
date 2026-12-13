import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, Lock } from "lucide-react";
import { Fragment, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { ExportButtons } from "@/components/ExportButtons";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DateInput } from "@/components/ui/date-input";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field, FormError } from "@/components/ui/form";
import { Select } from "@/components/ui/input";
import { api, type IcpOverview, type VatItem, type VatPeriod, type VatReturn } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

const today = () => new Date().toISOString().slice(0, 10);

function Amount({ rounded, exact, strong }: { rounded: string | null; exact: string | null; strong?: boolean }) {
  if (rounded === null) return <td className="p-2" />;
  const differs = exact !== null && Number(exact) !== Number(rounded);
  return (
    <td className="whitespace-nowrap p-1 text-right align-top sm:p-2">
      <div className={cn("inline-block min-w-[4.25rem] rounded border bg-background px-1 py-1 text-xs tabular-nums sm:min-w-[7rem] sm:px-2 sm:text-sm", strong && "font-semibold")}>{formatMoney(rounded)}</div>
      {differs && <div className="mt-0.5 text-xs text-muted-foreground tabular-nums">{formatMoney(exact)}</div>}
    </td>
  );
}

function Items({ items }: { items: VatItem[] }) {
  const { t } = useTranslation();
  if (!items.length) return <p className="px-2 py-1 text-sm text-muted-foreground">{t("vatReturn.none")}</p>;
  return (
    <table className="w-full text-xs">
      <tbody>
        {items.map((i) => (
          <tr key={`${i.kind}-${i.id}`} className="border-t border-dashed">
            <td className="py-1 pl-8 pr-2">{i.link ? <Link className="text-primary hover:underline" to={i.link}>{i.number}</Link> : i.number}</td>
            <td className="px-2 py-1">{i.relation_name}</td>
            <td className="whitespace-nowrap px-2 py-1">{formatDate(i.date)}</td>
            <td className="whitespace-nowrap px-2 py-1 text-right tabular-nums">{formatMoney(i.net)}</td>
            <td className="whitespace-nowrap px-2 py-1 text-right tabular-nums">{formatMoney(i.vat)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ReturnView({ qs, period, onFiled }: { qs: string; period: VatPeriod | null; onFiled: () => void }) {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [confirm, setConfirm] = useState(false);
  const q = useQuery({ queryKey: ["vat-return", qs], queryFn: () => api<VatReturn>(`/reports/vat-return?${qs}`) });
  const file = useMutation({ mutationFn: () => api(`/vat-periods/${period!.id}/file`, { method: "POST" }), onSuccess: () => { setConfirm(false); onFiled(); } });
  const d = q.data;
  if (!d) return <FormError message={q.error?.message} />;
  const toggle = (k: string) => setOpen((s) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const row = (key: string, code: string, label: string, net: [string | null, string | null], vat: [string | null, string | null], items: VatItem[] | null, strong = false) => (
    <Fragment key={key}>
      <tr className={cn("border-t", items && "cursor-pointer hover:bg-muted/50")} onClick={items ? () => toggle(key) : undefined}>
        <td className="w-7 py-1 pl-2 pr-0 align-top font-semibold sm:w-12 sm:p-2">{code}</td>
        <td className="p-1 align-top text-xs [overflow-wrap:anywhere] sm:p-2 sm:text-sm">
          {items ? (
            <button type="button" className="flex items-start gap-1 text-left" aria-expanded={open.has(key)} onClick={(e) => { e.stopPropagation(); toggle(key); }}>
              {open.has(key) ? <ChevronDown className="mt-0.5 h-3.5 w-3.5 shrink-0 sm:h-4 sm:w-4" aria-hidden /> : <ChevronRight className="mt-0.5 h-3.5 w-3.5 shrink-0 sm:h-4 sm:w-4" aria-hidden />}
              <span>{label}{items.length > 0 && <span className="text-muted-foreground"> ({items.length})</span>}</span>
            </button>
          ) : <span className={cn(strong && "font-semibold")}>{label}</span>}
        </td>
        <Amount rounded={net[0]} exact={net[1]} />
        <Amount rounded={vat[0]} exact={vat[1]} strong={strong} />
      </tr>
      {items && open.has(key) && <tr><td colSpan={4} className="bg-muted/30 pb-2"><Items items={items} /></td></tr>}
    </Fragment>
  );
  const sections = Object.entries(d.sections);
  const canFile = period && period.status === "open" && period.ended && hasRole("admin", "boekhouder");
  const totalPositive = Number(d.total_rounded) >= 0;
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="grid gap-1">
          <h2 className="text-lg font-semibold">{d.label}</h2>
          <p className="text-sm text-muted-foreground">{formatDate(d.date_from)} t/m {formatDate(d.date_to)}
            {period?.status === "filed" && <> · <Badge tone="success">{t("years.filed")}</Badge></>}</p>
        </div>
        <div className="flex flex-wrap items-start gap-2">
          {canFile && <Button size="sm" onClick={() => setConfirm(true)}><Lock /> {t("years.markFiled")}</Button>}
          <ExportButtons path={`/reports/vat-return?${qs}`} name={`btw-aangifte-${d.date_from}`} />
        </div>
      </div>
      <FormError message={file.error?.message} />
      {!d.ledger.matches && <FormError message={t("vatReturn.ledgerMismatch", { a: formatMoney(d.ledger["5a"]), b: formatMoney(d.ledger["5b"]) })} />}
      {d.kor_invoices > 0 && <p className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm">{t("vatReturn.kor", { n: d.kor_invoices })}</p>}
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          {sections.map(([s, title]) => (
            <tbody key={s}>
              <tr className="bg-muted">
                <th colSpan={2} className="p-2 text-left font-semibold">{s}. {title}</th>
                <th className="p-2 text-right text-xs font-medium">{s !== "5" && <><span className="sm:hidden">{t("vatReturn.amountShort")}</span><span className="hidden sm:inline">{t("vatReturn.amount")}</span></>}</th>
                <th className="p-2 text-right text-xs font-medium"><span className="sm:hidden">{t("vatReturn.vatShort")}</span><span className="hidden sm:inline">{t("vatReturn.vat")}</span></th>
              </tr>
              {s !== "5" && d.rubrieken.filter((r) => r.section === s).map((r) =>
                row(r.code, r.code, r.label, [r.net_rounded, r.net], r.has_vat ? [r.vat_rounded, r.vat] : [null, null], r.items))}
              {s === "5" && <>
                {row("5a", "5a", `${t("vatReturn.r5a")} (1a t/m 4b)`, [null, null], [d["5a_rounded"], d["5a"]], Number(d.corrections_5a.vat) ? d.corrections_5a.items : null)}
                {row("5b", "5b", t("vatReturn.r5b"), [null, null], [d["5b_rounded"], d["5b"]], d["5b_items"])}
                {row("5c", "5c", t("vatReturn.r5c"), [null, null], [d["5c_rounded"], d["5c"]], null)}
                {row("tot", "", totalPositive ? t("vatReturn.total") : t("vatReturn.refund"), [null, null],
                     [String(Math.abs(Number(d.total_rounded))), String(Math.abs(Number(d.total)))], null, true)}
              </>}
            </tbody>
          ))}
        </table>
      </div>
      {Number(d.corrections_5a.vat) !== 0 && <p className="text-xs text-muted-foreground">{t("vatReturn.corrections")}: {formatMoney(d.corrections_5a.vat)}</p>}
      <p className="text-xs text-muted-foreground">{t("vatReturn.rounding")}</p>
      {d.not_in_return.length > 0 && (
        <Card><CardContent className="grid gap-2 pt-6">
          <h3 className="font-medium">{t("vatReturn.notInReturn")}</h3>
          <Items items={d.not_in_return} />
        </CardContent></Card>
      )}
      {period && <ConfirmDialog open={confirm} onOpenChange={setConfirm} title={t("years.markFiled")} message={t("years.fileConfirm", { label: period.label })}
        confirmLabel={t("years.markFiled")} busy={file.isPending} onConfirm={() => file.mutate()} />}
    </div>
  );
}

function IcpView({ qs }: { qs: string }) {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["icp", qs], queryFn: () => api<IcpOverview>(`/reports/icp?${qs}`) });
  const d = q.data;
  if (!d) return <FormError message={q.error?.message} />;
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="grid max-w-2xl gap-1"><h2 className="text-lg font-semibold">{t("vatReturn.icp")} {d.label}</h2><p className="text-sm text-muted-foreground">{t("vatReturn.icpHint")}</p></div>
        <ExportButtons path={`/reports/icp?${qs}`} name={`icp-${d.date_from}`} />
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left"><tr>
            <th className="p-2 font-medium">{t("vatReturn.country")}</th><th className="p-2 font-medium">{t("vatReturn.vatNumber")}</th>
            <th className="p-2 font-medium">{t("vatReturn.customer")}</th><th className="p-2 text-right font-medium">{t("vatReturn.amount")}</th>
          </tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={`${r.country}-${r.vat_number}-${r.relation_id}`} className="border-t align-top">
                <td className="p-2">{r.country}</td>
                <td className="p-2 tabular-nums">{r.vat_number || <Badge tone="destructive">{t("vatReturn.missingVat")}</Badge>}</td>
                <td className="p-2">
                  <Link className="font-medium text-primary hover:underline" to={`/relaties/${r.relation_id}`}>{r.relation_name}</Link>
                  <ul className="mt-1 grid gap-0.5 text-xs text-muted-foreground">
                    {r.invoices.map((i) => <li key={i.id}><Link className="hover:underline" to={`/facturen/${i.id}`}>{i.number}</Link> · {formatDate(i.date)} · {formatMoney(i.amount)}</li>)}
                  </ul>
                </td>
                <td className="whitespace-nowrap p-2 text-right tabular-nums">{formatMoney(r.amount_rounded)}
                  {Number(r.amount) !== Number(r.amount_rounded) && <div className="text-xs text-muted-foreground">{formatMoney(r.amount)}</div>}</td>
              </tr>
            ))}
            <tr className="border-t-2 font-semibold"><td colSpan={3} className="p-2">{t("reports.total")}</td>
              <td className="whitespace-nowrap p-2 text-right tabular-nums">{formatMoney(d.total)}</td></tr>
          </tbody>
        </table>
      </div>
      {d.rows.length === 0 && <p className="text-sm text-muted-foreground">{t("reports.noData")}</p>}
    </div>
  );
}

export function VatReturnPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") === "icp" ? "icp" : "return";
  const periods = useQuery({ queryKey: ["vat-periods"], queryFn: () => api<VatPeriod[]>("/vat-periods") });
  const list = periods.data ?? [];
  const param = sp.get("periode");
  const [from, setFrom] = useState<string | null>(`${new Date().getFullYear()}-01-01`);
  const [to, setTo] = useState<string | null>(today());
  const fallback = list.find((p) => p.ended && p.status === "open") ?? list.find((p) => p.ended) ?? list[0];
  const custom = param === "anders";
  const period = custom ? null : list.find((p) => String(p.id) === param) ?? fallback ?? null;
  const qs = custom ? `date_from=${from ?? today()}&date_to=${to ?? today()}` : period ? `period_id=${period.id}` : null;
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); n.set(k, v); setSp(n, { replace: true }); };

  return (
    <div className="grid gap-6">
      <div className="grid max-w-3xl gap-1"><h1 className="text-2xl font-semibold">{t("vatReturn.title")}</h1><p className="text-sm text-muted-foreground">{t("vatReturn.hint")}</p></div>
      <nav className="flex gap-1 border-b" aria-label="Tabbladen">
        {(["return", "icp"] as const).map((k) => (
          <button key={k} type="button" onClick={() => set("tab", k)} aria-current={tab === k ? "page" : undefined}
            className={cn("whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium",
                          tab === k ? "border-primary text-primary" : "border-transparent text-muted-foreground hover:text-foreground")}>
            {k === "icp" ? t("vatReturn.icp") : t("vatReturn.returnTab")}
          </button>
        ))}
      </nav>
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-64"><Field id="vat-period" label={t("vatReturn.period")}>
          <Select value={custom ? "anders" : period ? String(period.id) : ""} onChange={(e) => set("periode", e.target.value)}>
            {list.map((p) => <option key={p.id} value={p.id}>{p.label}{p.status === "filed" ? ` · ${t("years.filed").toLowerCase()}` : ""}</option>)}
            <option value="anders">{t("vatReturn.custom")}</option>
          </Select>
        </Field></div>
        {custom && <>
          <div className="w-44"><Field id="vat-from" label={t("reports.from")}><DateInput value={from} onChange={setFrom} /></Field></div>
          <div className="w-44"><Field id="vat-to" label={t("reports.to")}><DateInput value={to} onChange={setTo} /></Field></div>
        </>}
      </div>
      <FormError message={periods.error?.message} />
      {qs && tab === "return" && <ReturnView key={qs} qs={qs} period={period}
        onFiled={() => { qc.invalidateQueries({ queryKey: ["vat-periods"] }); qc.invalidateQueries({ queryKey: ["vat-return"] }); qc.invalidateQueries({ queryKey: ["book-year"] }); }} />}
      {qs && tab === "icp" && <IcpView qs={qs} />}
    </div>
  );
}
