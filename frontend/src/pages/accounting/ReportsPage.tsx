import { useQuery } from "@tanstack/react-query";
import { FileDown } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DateInput } from "@/components/ui/date-input";
import { Field, FormError } from "@/components/ui/form";
import { ExportButtons } from "@/components/ExportButtons";
import { Select } from "@/components/ui/input";
import { api, download, type AnnualSummary, type Aging, type AgingBucket, type BookYear, type ProfitLossCompare, type TrialBalance } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";
import { CompareSide } from "./CompareSide";
import { LedgerCardPanel } from "./LedgerCardPanel";

const TABS = ["pl", "trial", "aging", "annual"] as const;
const BUCKETS: AgingBucket[] = ["not_due", "d0_30", "d31_60", "d61_90", "d90_plus"];
const today = () => new Date().toISOString().slice(0, 10);

function Period({ from, to, setFrom, setTo }: { from: string | null; to: string | null; setFrom: (v: string | null) => void; setTo: (v: string | null) => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap gap-3">
      <div className="w-44"><Field id="rp-from" label={t("reports.from")}><DateInput value={from} onChange={setFrom} /></Field></div>
      <div className="w-44"><Field id="rp-to" label={t("reports.to")}><DateInput value={to} onChange={setTo} /></Field></div>
    </div>
  );
}

function ProfitLossView({ from, to }: { from: string; to: string }) {
  const { t } = useTranslation();
  const [account, setAccount] = useState<number | null>(null);
  const qs = `date_from=${from}&date_to=${to}`;
  const q = useQuery({ queryKey: ["pl", from, to], queryFn: () => api<ProfitLossCompare>(`/reports/profit-loss?${qs}&compare=true`) });
  const d = q.data;
  if (!d) return <FormError message={q.error?.message} />;
  const cur = `${formatDate(d.date_from)} – ${formatDate(d.date_to)}`;
  const prev = `${formatDate(d.previous.date_from)} – ${formatDate(d.previous.date_to)}`;
  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="text-sm text-muted-foreground">{t("compare.previous")}: {prev}</p>
        <ExportButtons path={`/reports/profit-loss?${qs}`} name={`winst-en-verlies-${from}`} />
      </div>
      <div className="grid gap-8 xl:grid-cols-2">
        <CompareSide title={t("reports.revenue")} cats={d.groups.filter((g) => g.side === "revenue")} total={d.revenue} previousTotal={d.previous.revenue}
          currentLabel={cur} previousLabel={t("compare.previous")} selected={account} onSelect={setAccount} />
        <CompareSide title={t("reports.costs")} cats={d.groups.filter((g) => g.side === "costs")} total={d.costs} previousTotal={d.previous.costs}
          currentLabel={cur} previousLabel={t("compare.previous")} selected={account} onSelect={setAccount} />
      </div>
      <div className="flex flex-wrap justify-between gap-2 rounded-md bg-muted px-3 py-2 text-lg font-semibold">
        <span>{t("reports.result")}</span>
        <span className="flex gap-6"><span className="tabular-nums">{formatMoney(d.result)}</span>
          <span className="text-base font-normal text-muted-foreground tabular-nums">{t("compare.previous")}: {formatMoney(d.previous.result)}</span></span>
      </div>
      {d.groups.length === 0 && <p className="text-sm text-muted-foreground">{t("reports.noData")}</p>}
      {account && <Card><CardContent className="pt-6"><LedgerCardPanel accountId={account} from={from} to={to} /></CardContent></Card>}
    </div>
  );
}

function TrialBalanceView({ from, to }: { from: string; to: string }) {
  const { t } = useTranslation();
  const [account, setAccount] = useState<number | null>(null);
  const qs = `date_from=${from}&date_to=${to}`;
  const q = useQuery({ queryKey: ["trial", from, to], queryFn: () => api<TrialBalance>(`/reports/trial-balance?${qs}`) });
  const d = q.data;
  if (!d) return <FormError message={q.error?.message} />;
  const cols = ["opening_debit", "opening_credit", "debit", "credit", "closing_debit", "closing_credit"] as const;
  const heads = [`${t("reports.opening")} D`, `${t("reports.opening")} C`, t("journal.debit"), t("journal.credit"), `${t("reports.closing")} D`, `${t("reports.closing")} C`];
  return (
    <div className="grid gap-4">
      <ExportButtons path={`/reports/trial-balance?${qs}`} name={`proefbalans-${from}`} />
      {!d.balanced && <FormError message={t("reports.notBalanced")} />}
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left"><tr><th className="p-2 font-medium">{t("journal.account")}</th>
            {heads.map((h) => <th key={h} className="p-2 text-right font-medium">{h}</th>)}</tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={r.account_id} className="border-t hover:bg-muted/50">
                <td className="p-2"><button type="button" className="text-left text-primary hover:underline" onClick={() => setAccount(r.account_id)}>{r.code} {r.name}</button></td>
                {cols.map((c) => <td key={c} className="whitespace-nowrap p-2 text-right tabular-nums">{Number(r[c]) ? formatMoney(r[c]) : ""}</td>)}
              </tr>
            ))}
            <tr className="border-t-2 font-semibold"><td className="p-2">{t("reports.total")}</td>
              {cols.map((c) => <td key={c} className="whitespace-nowrap p-2 text-right tabular-nums">{formatMoney(d.totals[c])}</td>)}</tr>
          </tbody>
        </table>
      </div>
      {account && <Card><CardContent className="pt-6"><LedgerCardPanel accountId={account} from={from} to={to} /></CardContent></Card>}
    </div>
  );
}

function AgingView({ asOf }: { asOf: string }) {
  const { t } = useTranslation();
  const [kind, setKind] = useState<"debtors" | "creditors">("debtors");
  const q = useQuery({ queryKey: ["aging", kind, asOf], queryFn: () => api<Aging>(`/reports/aging?kind=${kind}&as_of=${asOf}`) });
  const d = q.data;
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex gap-2" role="group">
          {(["debtors", "creditors"] as const).map((k) => (
            <Button key={k} variant={kind === k ? "default" : "outline"} aria-pressed={kind === k} onClick={() => setKind(k)}>{t(`reports.${k}`)}</Button>
          ))}
        </div>
        <ExportButtons path={`/reports/aging?kind=${kind}&as_of=${asOf}`} name={`${kind === "debtors" ? "debiteuren" : "crediteuren"}-${asOf}`} />
      </div>
      <FormError message={q.error?.message} />
      {d && (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="bg-muted text-left"><tr><th className="p-2 font-medium">{t("journal.relation")}</th>
              {BUCKETS.map((b) => <th key={b} className="p-2 text-right font-medium">{t(`reports.buckets.${b}`)}</th>)}
              <th className="p-2 text-right font-medium">{t("reports.total")}</th></tr></thead>
            <tbody>
              {d.relations.map((r) => (
                <tr key={r.relation_id} className="border-t align-top">
                  <td className="p-2">
                    <Link className="font-medium text-primary hover:underline" to={`/relaties/${r.relation_id}`}>{r.relation_name}</Link>
                    <ul className="mt-1 grid gap-0.5 text-xs text-muted-foreground">
                      {r.items.map((i) => <li key={i.link}><Link className="hover:underline" to={i.link}>{i.number}</Link> · {formatDate(i.due_date)} · {formatMoney(i.open_amount)}</li>)}
                    </ul>
                  </td>
                  {BUCKETS.map((b) => <td key={b} className={cn("whitespace-nowrap p-2 text-right tabular-nums", b === "d90_plus" && Number(r[b]) && "text-destructive")}>{Number(r[b]) ? formatMoney(r[b]) : ""}</td>)}
                  <td className="whitespace-nowrap p-2 text-right font-medium tabular-nums">{formatMoney(r.total)}</td>
                </tr>
              ))}
              <tr className="border-t-2 font-semibold"><td className="p-2">{t("reports.total")}</td>
                {BUCKETS.map((b) => <td key={b} className="whitespace-nowrap p-2 text-right tabular-nums">{formatMoney(d.totals[b])}</td>)}
                <td className="whitespace-nowrap p-2 text-right tabular-nums">{formatMoney(d.totals.total)}</td></tr>
            </tbody>
          </table>
        </div>
      )}
      {d?.relations.length === 0 && <p className="text-sm text-muted-foreground">{t("reports.noData")}</p>}
    </div>
  );
}

function AnnualView() {
  const { t } = useTranslation();
  const years = useQuery({ queryKey: ["book-years"], queryFn: () => api<BookYear[]>("/book-years") });
  const [sel, setSel] = useState<number | null>(null);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const list = years.data ?? [];
  const id = sel ?? list.find((y) => !y.contains_today)?.id ?? list[0]?.id ?? null;
  const q = useQuery({ queryKey: ["annual", id], enabled: !!id, queryFn: () => api<AnnualSummary>(`/reports/annual?book_year_id=${id}`) });
  const d = q.data;
  const prevLabel = t("compare.previous");
  return (
    <div className="grid gap-6">
      <p className="max-w-3xl text-sm text-muted-foreground">{t("annual.hint")}</p>
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-40"><Field id="an-year" label={t("years.single")}>
          <Select value={id ?? ""} onChange={(e) => setSel(Number(e.target.value))}>
            {list.map((y) => <option key={y.id} value={y.id}>{y.name}</option>)}
          </Select>
        </Field></div>
        <Button disabled={!d} onClick={() => { setPdfError(null); download(`/reports/annual.pdf?book_year_id=${id}`, `jaaroverzicht-${d?.book_year.name}.pdf`).catch((e) => setPdfError(e.message)); }}>
          <FileDown /> {t("annual.pdf")}
        </Button>
      </div>
      <FormError message={pdfError ?? q.error?.message ?? years.error?.message} />
      {d && <>
        {!d.is_final && <p className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm">{t("annual.interim")}</p>}
        {d.is_final && !d.closed && <p className="text-sm text-muted-foreground">{t("annual.notClosed")}</p>}
        <div className="grid gap-3 sm:grid-cols-3">
          {([["reports.revenue", d.profit_loss.revenue, d.profit_loss.previous.revenue], ["reports.costs", d.profit_loss.costs, d.profit_loss.previous.costs],
             ["reports.result", d.profit_loss.result, d.profit_loss.previous.result]] as const).map(([k, v, p]) => (
            <Card key={k}><CardContent className="grid gap-1 pt-6">
              <div className="text-sm text-muted-foreground">{t(k)}</div>
              <div className="text-2xl font-semibold tabular-nums">{formatMoney(v)}</div>
              <div className="text-xs text-muted-foreground tabular-nums">{prevLabel}: {formatMoney(p)}</div>
            </CardContent></Card>
          ))}
        </div>
        <Card><CardContent className="grid gap-8 pt-6 xl:grid-cols-2">
          <CompareSide title={t("balance.assets")} cats={d.balance.assets} total={d.balance.total_assets} previousTotal={d.balance.previous.total_assets}
            currentLabel={formatDate(d.balance.as_of)} previousLabel={formatDate(d.balance.previous.as_of)} />
          <CompareSide title={t("balance.liabilities")} cats={d.balance.liabilities} total={d.balance.total_liabilities} previousTotal={d.balance.previous.total_liabilities}
            currentLabel={formatDate(d.balance.as_of)} previousLabel={formatDate(d.balance.previous.as_of)} />
        </CardContent></Card>
        <Card><CardContent className="grid gap-8 pt-6 xl:grid-cols-2">
          <CompareSide title={t("reports.revenue")} cats={d.profit_loss.groups.filter((g) => g.side === "revenue")} total={d.profit_loss.revenue}
            previousTotal={d.profit_loss.previous.revenue} currentLabel={d.book_year.name} previousLabel={prevLabel} />
          <CompareSide title={t("reports.costs")} cats={d.profit_loss.groups.filter((g) => g.side === "costs")} total={d.profit_loss.costs}
            previousTotal={d.profit_loss.previous.costs} currentLabel={d.book_year.name} previousLabel={prevLabel} />
        </CardContent></Card>
        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="lg:col-span-2"><CardContent className="grid gap-2 pt-6 text-sm">
            <h3 className="font-semibold">{t("annual.vatTotals")}</h3>
            <table className="w-full">
              <thead className="text-xs text-muted-foreground"><tr><th className="text-left font-medium">{t("years.period")}</th><th className="text-right font-medium">5a {t("vatReturn.r5a").toLowerCase()}</th><th className="text-right font-medium">5b {t("vatReturn.r5b").toLowerCase()}</th><th className="text-right font-medium">{t("reports.total")}</th></tr></thead>
              <tbody>
                {d.vat.periods.map((p) => (
                  <tr key={p.id} className="border-t"><td className="py-1"><Link className="text-primary hover:underline" to={`/btw?periode=${p.id}`}>{p.label}</Link></td>
                    <td className="py-1 text-right tabular-nums">{formatMoney(p["5a"])}</td><td className="py-1 text-right tabular-nums">{formatMoney(p["5b"])}</td>
                    <td className="py-1 text-right tabular-nums">{formatMoney(p.total)}</td></tr>
                ))}
                <tr className="border-t-2 font-semibold"><td className="py-1">{t("reports.total")}</td><td className="py-1 text-right tabular-nums">{formatMoney(d.vat["5a"])}</td>
                  <td className="py-1 text-right tabular-nums">{formatMoney(d.vat["5b"])}</td><td className="py-1 text-right tabular-nums">{formatMoney(d.vat.total)}</td></tr>
              </tbody>
            </table>
          </CardContent></Card>
          {([["annual.debtors", d.debtors], ["annual.creditors", d.creditors]] as const).map(([k, v]) => (
            <Card key={k}><CardContent className="grid gap-2 pt-6 text-sm">
              <h3 className="font-semibold">{t(k)} {formatDate(d.as_of)}</h3>
              {v.relations.map((r) => <div key={r.name} className="flex justify-between gap-2 border-t py-1"><span>{r.name}</span><span className="tabular-nums">{formatMoney(r.total)}</span></div>)}
              {v.relations.length === 0 && <p className="text-muted-foreground">{t("common.none")}</p>}
              <div className="flex justify-between border-t-2 pt-1 font-semibold"><span>{t("reports.total")}</span><span className="tabular-nums">{formatMoney(v.total)}</span></div>
            </CardContent></Card>
          ))}
        </div>
      </>}
    </div>
  );
}

export function ReportsPage() {
  const { t } = useTranslation();
  const [sp, setSp] = useSearchParams();
  const tab = (TABS as readonly string[]).includes(sp.get("tab") ?? "") ? (sp.get("tab") as (typeof TABS)[number]) : "pl";
  const [from, setFrom] = useState<string | null>(`${new Date().getFullYear()}-01-01`);
  const [to, setTo] = useState<string | null>(today());
  const f = from ?? `${new Date().getFullYear()}-01-01`, tt = to ?? today();
  return (
    <div className="grid gap-6">
      <h1 className="text-2xl font-semibold">{t("reports.title")}</h1>
      <nav className="flex gap-1 overflow-x-auto border-b" aria-label="Tabbladen">
        {TABS.map((k) => (
          <button key={k} type="button" onClick={() => setSp({ tab: k })} aria-current={tab === k ? "page" : undefined}
            className={cn("whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium",
                          tab === k ? "border-primary text-primary" : "border-transparent text-muted-foreground hover:text-foreground")}>
            {k === "annual" ? t("annual.title") : t(`reports.${k}`)}
          </button>
        ))}
      </nav>
      {tab === "annual" ? null : tab === "aging"
        ? <div className="w-44"><Field id="rp-asof" label={t("reports.asOf")}><DateInput value={to} onChange={setTo} /></Field></div>
        : <Period from={from} to={to} setFrom={setFrom} setTo={setTo} />}
      {tab === "pl" && <ProfitLossView from={f} to={tt} />}
      {tab === "trial" && <TrialBalanceView from={f} to={tt} />}
      {tab === "aging" && <AgingView asOf={tt} />}
      {tab === "annual" && <AnnualView />}
    </div>
  );
}
