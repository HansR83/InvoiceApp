import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { RevenueCostChart } from "@/components/charts/RevenueCostChart";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { api, type Dashboard, type InvoiceListItem, type Page, type PurchaseListItem } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

function daysLate(due: string): number {
  const [y, m, d] = due.split("-").map(Number);
  const now = new Date();
  return Math.round((Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) - Date.UTC(y, m - 1, d)) / 86_400_000);
}

function Tile({ label, value, hint, to }: { label: string; value: string; hint?: string; to?: string }) {
  const body = (
    <>
      <div className="text-sm text-muted-foreground">{label}</div>
      <div className="text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="text-xs text-muted-foreground">{hint}</div>}
    </>
  );
  return to ? <Link to={to} className="grid gap-1 rounded-lg border bg-card p-4 shadow-sm hover:bg-muted/50">{body}</Link>
            : <div className="grid gap-1 rounded-lg border bg-card p-4 shadow-sm">{body}</div>;
}

interface OpenRow { key: string; to: string; title: string; due: string; open: string; overdue: boolean }

function OpenList({ title, rows, total, allTo, allLabel }: { title: string; rows: OpenRow[] | undefined; total: number; allTo: string; allLabel: string }) {
  const { t } = useTranslation();
  const sum = rows?.reduce((s, r) => s + Math.round(Number(r.open) * 100), 0) ?? 0;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-baseline justify-between gap-2">
          <span>{title}</span>
          {!!rows?.length && <span className="text-base font-normal tabular-nums">{formatMoney((sum / 100).toFixed(2))}</span>}
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3">
        {rows?.length === 0 && <p className="text-sm text-muted-foreground">{t("dash.noUnpaid")}</p>}
        <ul className="grid gap-2 text-sm">
          {rows?.map((r) => (
            <li key={r.key} className="flex flex-wrap items-center justify-between gap-2 border-b pb-2">
              <span className="grid">
                <Link to={r.to} className="font-medium text-primary hover:underline">{r.title}</Link>
                <span className={cn("text-muted-foreground", r.overdue && "font-medium text-destructive")}>
                  {r.overdue ? t("dash.late", { days: daysLate(r.due) }) : t("dash.dueOn", { date: formatDate(r.due) })}
                </span>
              </span>
              <span className="tabular-nums">{formatMoney(r.open)}</span>
            </li>
          ))}
        </ul>
        {total > (rows?.length ?? 0) && <p className="text-xs text-muted-foreground">+ {total - (rows?.length ?? 0)}</p>}
        <Link to={allTo} className="text-sm text-primary hover:underline">{allLabel}</Link>
      </CardContent>
    </Card>
  );
}

export function DashboardPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const thisYear = new Date().getFullYear();
  const [year, setYear] = useState(thisYear);
  const dash = useQuery({ queryKey: ["dashboard", year], queryFn: () => api<Dashboard>(`/reports/dashboard?year=${year}`) });
  const sales = useQuery({ queryKey: ["invoices", "dash-open"], queryFn: () => api<Page<InvoiceListItem>>("/invoices?open_only=true&page_size=50") });
  const purchases = useQuery({ queryKey: ["purchases", "dash-open"], queryFn: () => api<PurchaseListItem[]>("/purchase-invoices/open") });
  const d = dash.data;
  const byDue = <T extends { due: string }>(rows: T[]) => [...rows].sort((a, b) => a.due.localeCompare(b.due));
  const salesRows = sales.data && byDue(sales.data.items.filter((i) => i.kind === "invoice").map((i) => ({
    key: `s${i.id}`, to: `/facturen/${i.id}`, title: `${i.number} · ${i.relation_name}`, due: i.due_date, open: i.open_amount, overdue: i.overdue })));
  const purchaseRows = purchases.data && byDue(purchases.data.map((i) => ({
    key: `p${i.id}`, to: `/inkoop/${i.id}`, title: `${i.relation_name} · ${i.supplier_invoice_number}`, due: i.due_date, open: i.open_amount, overdue: i.overdue })));

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("dashboard.welcome", { name: user?.full_name || user?.email })}</h1>
        <Select aria-label={t("reports.year")} className="w-28" value={year} onChange={(e) => setYear(Number(e.target.value))}>
          {Array.from({ length: 6 }, (_, i) => thisYear - i).map((y) => <option key={y} value={y}>{y}</option>)}
        </Select>
      </div>
      {d && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Tile label={t("dash.revenueYear", { year })} value={formatMoney(d.revenue_year)} to="/rapportages?tab=pl" />
          <Tile label={t("dash.costsYear", { year })} value={formatMoney(d.costs_year)} to="/rapportages?tab=pl" />
          <Tile label={t("dash.resultYear", { year })} value={formatMoney(d.result_year)} />
          <Tile label={t("dash.liquid")} value={formatMoney(d.liquid)} to="/balans" />
          <Tile label={t("dash.receivables")} value={formatMoney(d.receivables)} to="/rapportages?tab=aging" />
          <Tile label={t("dash.payables")} value={formatMoney(d.payables)} to="/rapportages?tab=aging" />
          <Tile label={t("dash.vat")} value={formatMoney(d.vat_balance)} hint={t("dash.vatHint")} to="/balans" />
        </div>
      )}
      <Card>
        <CardHeader><CardTitle>{t("dash.chart")} {year}</CardTitle></CardHeader>
        <CardContent>{d ? <RevenueCostChart months={d.months} year={year} /> : <p className="text-sm text-muted-foreground">{dash.error?.message ?? t("common.loading")}</p>}</CardContent>
      </Card>
      {d && (d.concept_sales > 0 || d.concept_purchases > 0) && (
        <p className="text-sm text-muted-foreground">{t("dash.concepts", { sales: d.concept_sales, purchases: d.concept_purchases })}</p>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <OpenList title={t("dash.unpaidSales")} rows={salesRows} total={sales.data?.total ?? 0} allTo="/facturen" allLabel={t("dash.allSales")} />
        <OpenList title={t("dash.unpaidPurchases")} rows={purchaseRows} total={purchaseRows?.length ?? 0} allTo="/inkoop" allLabel={t("dash.allPurchases")} />
      </div>
      <p className="text-sm text-muted-foreground">{t("dashboard.phaseNote")}</p>
    </div>
  );
}
