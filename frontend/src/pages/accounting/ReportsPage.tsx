import { useQuery } from "@tanstack/react-query";
import { FileDown } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DateInput } from "@/components/ui/date-input";
import { Field, FormError } from "@/components/ui/form";
import { api, download, type Aging, type AgingBucket, type ProfitLoss, type TrialBalance } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";
import { LedgerCardPanel } from "./LedgerCardPanel";

const TABS = ["pl", "trial", "aging"] as const;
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
  const q = useQuery({ queryKey: ["pl", from, to], queryFn: () => api<ProfitLoss>(`/reports/profit-loss?date_from=${from}&date_to=${to}`) });
  const d = q.data;
  if (!d) return <FormError message={q.error?.message} />;
  const side = (s: "revenue" | "costs", title: string, total: string) => (
    <section className="grid content-start gap-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      {d.groups.filter((g) => g.side === s).map((g) => (
        <div key={g.category} className="grid gap-1">
          <div className="flex justify-between border-b pb-1 text-sm font-medium"><span>{g.category}</span><span className="tabular-nums">{formatMoney(g.total)}</span></div>
          {g.accounts.map((a) => (
            <button key={a.account_id} type="button" onClick={() => setAccount(a.account_id)} aria-pressed={account === a.account_id}
              className={cn("flex justify-between gap-2 rounded px-2 py-1 text-left text-sm hover:bg-muted", account === a.account_id && "bg-muted text-primary")}>
              <span><span className="text-muted-foreground">{a.code}</span> {a.name}</span><span className="tabular-nums">{formatMoney(a.amount)}</span>
            </button>
          ))}
        </div>
      ))}
      <div className="flex justify-between border-t-2 pt-2 font-semibold"><span>{t("reports.total")}</span><span className="tabular-nums">{formatMoney(total)}</span></div>
    </section>
  );
  return (
    <div className="grid gap-6">
      <div className="grid gap-8 md:grid-cols-2">{side("revenue", t("reports.revenue"), d.revenue)}{side("costs", t("reports.costs"), d.costs)}</div>
      <div className="flex justify-between rounded-md bg-muted px-3 py-2 text-lg font-semibold"><span>{t("reports.result")}</span><span className="tabular-nums">{formatMoney(d.result)}</span></div>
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
      <div className="flex justify-end"><Button variant="outline" onClick={() => download(`/reports/trial-balance?${qs}&format=csv`, "proefbalans.csv")}><FileDown /> {t("reports.csv")}</Button></div>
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
      <div className="flex gap-2" role="group">
        {(["debtors", "creditors"] as const).map((k) => (
          <Button key={k} variant={kind === k ? "default" : "outline"} aria-pressed={kind === k} onClick={() => setKind(k)}>{t(`reports.${k}`)}</Button>
        ))}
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
            {t(`reports.${k}`)}
          </button>
        ))}
      </nav>
      {tab === "aging"
        ? <div className="w-44"><Field id="rp-asof" label={t("reports.asOf")}><DateInput value={to} onChange={setTo} /></Field></div>
        : <Period from={from} to={to} setFrom={setFrom} setTo={setTo} />}
      {tab === "pl" && <ProfitLossView from={f} to={tt} />}
      {tab === "trial" && <TrialBalanceView from={f} to={tt} />}
      {tab === "aging" && <AgingView asOf={tt} />}
    </div>
  );
}
