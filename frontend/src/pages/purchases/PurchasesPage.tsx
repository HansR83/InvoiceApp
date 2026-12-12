import { useQuery } from "@tanstack/react-query";
import { Paperclip, Plus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { useDebounced } from "@/hooks/useDebounced";
import { api, type Page, type PurchaseListItem, type PurchaseStatus } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";

const TONES: Record<PurchaseStatus, "default" | "success" | "warning"> = { concept: "default", open: "warning", partially_paid: "warning", paid: "success" };

export function PurchaseBadges({ inv }: { inv: PurchaseListItem }) {
  const { t } = useTranslation();
  return (
    <span className="flex flex-wrap gap-1">
      <Badge tone={TONES[inv.status]}>{t(`purchases.statuses.${inv.status}`)}</Badge>
      {inv.overdue && <Badge tone="destructive">{t("purchases.overdueBadge")}</Badge>}
    </span>
  );
}

export function PurchasesPage() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const { hasRole } = useAuth();
  const canWrite = hasRole("admin", "boekhouder");
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q);
  const params = new URLSearchParams({ page: String(page), page_size: "50" });
  if (dq) params.set("q", dq);
  if (filter === "open") params.set("open_only", "true");
  else if (filter === "overdue") params.set("overdue", "true");
  else if (filter) params.set("status", filter);
  const list = useQuery({ queryKey: ["purchases", params.toString()], queryFn: () => api<Page<PurchaseListItem>>(`/purchase-invoices?${params}`) });
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / list.data.page_size)) : 1;

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("purchases.title")}</h1>
        {canWrite && <Button onClick={() => nav("/inkoop/nieuw")}><Plus /> {t("purchases.new")}</Button>}
      </div>
      <div className="grid gap-3 md:grid-cols-[2fr_1fr]">
        <Input type="search" aria-label={t("common.search")} placeholder={t("purchases.search")} value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select aria-label="Filter" value={filter} onChange={(e) => { setFilter(e.target.value); setPage(1); }}>
          <option value="">{t("purchases.all")}</option>
          <option value="open">{t("purchases.openOnly")}</option>
          <option value="overdue">{t("purchases.overdueOnly")}</option>
          {(["concept", "open", "partially_paid", "paid"] as PurchaseStatus[]).map((s) => <option key={s} value={s}>{t(`purchases.statuses.${s}`)}</option>)}
        </Select>
      </div>
      {list.data?.items.length === 0 && <p className="text-muted-foreground">{t("purchases.none")}</p>}
      <div className="hidden overflow-x-auto rounded-lg border md:block">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left"><tr>
            <th className="p-3 font-medium">{t("purchases.supplier")}</th><th className="p-3 font-medium">{t("purchases.number")}</th>
            <th className="p-3 font-medium">{t("purchases.date")}</th><th className="p-3 font-medium">{t("purchases.due")}</th>
            <th className="p-3 text-right font-medium">{t("purchases.gross")}</th><th className="p-3 text-right font-medium">{t("purchases.open")}</th>
            <th className="p-3 font-medium">Status</th>
          </tr></thead>
          <tbody>
            {list.data?.items.map((inv) => (
              <tr key={inv.id} className="border-t hover:bg-muted/50">
                <td className="p-3"><Link className="font-medium text-primary hover:underline" to={`/inkoop/${inv.id}`}>{inv.relation_name}</Link></td>
                <td className="p-3"><span className="inline-flex items-center gap-1">{inv.supplier_invoice_number}
                  {inv.has_document && <Paperclip className="h-3.5 w-3.5 text-muted-foreground" aria-label={t("purchases.document")} />}</span></td>
                <td className="p-3">{formatDate(inv.invoice_date)}</td>
                <td className="p-3">{formatDate(inv.due_date)}</td>
                <td className="p-3 text-right tabular-nums">{formatMoney(inv.total_gross)}</td>
                <td className="p-3 text-right tabular-nums">{inv.status !== "concept" && formatMoney(inv.open_amount)}</td>
                <td className="p-3"><PurchaseBadges inv={inv} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="grid gap-3 md:hidden">
        {list.data?.items.map((inv) => (
          <li key={inv.id}>
            <Link to={`/inkoop/${inv.id}`} className="block rounded-lg border bg-card p-4">
              <div className="flex justify-between gap-2"><span className="font-medium">{inv.relation_name}</span><span className="tabular-nums">{formatMoney(inv.total_gross)}</span></div>
              <div className="text-sm text-muted-foreground">{inv.supplier_invoice_number} · {formatDate(inv.invoice_date)}</div>
              <div className="mt-2"><PurchaseBadges inv={inv} /></div>
            </Link>
          </li>
        ))}
      </ul>
      {pages > 1 && (
        <div className="flex items-center justify-between">
          <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t("common.previous")}</Button>
          <span className="text-sm text-muted-foreground">{t("common.page", { page, pages })}</span>
          <Button variant="outline" disabled={page >= pages} onClick={() => setPage(page + 1)}>{t("common.next")}</Button>
        </div>
      )}
    </div>
  );
}
