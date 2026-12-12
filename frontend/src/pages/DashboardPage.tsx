import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, type InvoiceListItem } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { StatusBadges } from "./invoices/InvoicesPage";

function daysLate(due: string): number {
  const [y, m, d] = due.split("-").map(Number);
  const now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((today - Date.UTC(y, m - 1, d)) / 86_400_000);
}

export function DashboardPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const overdue = useQuery({ queryKey: ["overdue"], queryFn: () => api<InvoiceListItem[]>("/invoices/overdue") });
  const total = overdue.data?.reduce((s, i) => s + Math.round(Number(i.open_amount) * 100), 0) ?? 0;
  return (
    <div className="grid gap-6">
      <h1 className="text-2xl font-semibold">{t("dashboard.welcome", { name: user?.full_name || user?.email })}</h1>
      <Card>
        <CardHeader>
          <CardTitle className="flex flex-wrap items-baseline justify-between gap-2">
            <span>{t("dashboard2.overdue")}</span>
            {!!overdue.data?.length && <span className="text-base font-normal tabular-nums text-destructive">{formatMoney((total / 100).toFixed(2))}</span>}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {overdue.data?.length === 0 && <p className="text-sm text-muted-foreground">{t("dashboard2.noOverdue")}</p>}
          <ul className="grid gap-2 text-sm">
            {overdue.data?.map((i) => (
              <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 border-b pb-2">
                <span className="grid">
                  <Link to={`/facturen/${i.id}`} className="font-medium text-primary hover:underline">{i.number} · {i.relation_name}</Link>
                  <span className="text-muted-foreground">{t("invoices.due")} {formatDate(i.due_date)} · {t("dashboard2.daysLate", { days: daysLate(i.due_date) })}</span>
                </span>
                <span className="flex items-center gap-2"><StatusBadges inv={{ ...i, overdue: false }} /><span className="tabular-nums">{formatMoney(i.open_amount)}</span></span>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
      <p className="text-sm text-muted-foreground">{t("dashboard.phaseNote")}</p>
    </div>
  );
}
