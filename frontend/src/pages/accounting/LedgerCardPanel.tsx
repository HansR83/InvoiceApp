import { useQuery } from "@tanstack/react-query";
import { FileDown } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { download, api, type LedgerCard } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";

export function sourceLink(type: string | null, id: number | null, entryId: number): string {
  if (type === "sales_invoice" && id) return `/facturen/${id}`;
  if (type === "purchase_invoice" && id) return `/inkoop/${id}`;
  return `/journaal?post=${entryId}`;
}

/** Ledger card (grootboekkaart): every booking on one account in a period, with running balance. */
export function LedgerCardPanel({ accountId, from, to }: { accountId: number; from: string; to: string }) {
  const { t } = useTranslation();
  const qs = `date_from=${from}&date_to=${to}`;
  const q = useQuery({ queryKey: ["ledger-card", accountId, from, to], queryFn: () => api<LedgerCard>(`/reports/ledger/${accountId}?${qs}`) });
  const d = q.data;
  if (!d) return <p className="text-sm text-muted-foreground">{q.error?.message ?? t("common.loading")}</p>;
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">{d.account.code} {d.account.name}</h3>
          <p className="text-xs text-muted-foreground">{formatDate(d.date_from)} – {formatDate(d.date_to)}</p>
        </div>
        <Button variant="outline" size="sm" onClick={() => download(`/reports/ledger/${accountId}?${qs}&format=csv`, `grootboekkaart-${d.account.code}.csv`)}>
          <FileDown /> {t("reports.csv")}
        </Button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-muted-foreground"><tr>
            <th className="py-1.5 pr-2 font-medium">{t("journal.date")}</th><th className="py-1.5 pr-2 font-medium">{t("journal.description")}</th>
            <th className="py-1.5 pl-2 text-right font-medium">{t("journal.debit")}</th><th className="py-1.5 pl-2 text-right font-medium">{t("journal.credit")}</th>
            <th className="py-1.5 pl-2 text-right font-medium">{t("reports.balance")}</th>
          </tr></thead>
          <tbody>
            <tr className="border-t text-muted-foreground"><td className="py-1.5 pr-2">{formatDate(d.date_from)}</td><td className="py-1.5 pr-2">{t("reports.opening")}</td>
              <td /><td /><td className="whitespace-nowrap py-1.5 pl-2 text-right tabular-nums">{formatMoney(d.opening)}</td></tr>
            {d.lines.map((l, i) => (
              <tr key={i} className="border-t align-top">
                <td className="whitespace-nowrap py-1.5 pr-2">{formatDate(l.date)}</td>
                <td className="py-1.5 pr-2">
                  <Link className="text-primary hover:underline" to={sourceLink(l.source_type, l.source_id, l.entry_id)}>{l.number}</Link>{" "}
                  {l.description}{l.relation_name && <span className="text-muted-foreground"> · {l.relation_name}</span>}
                </td>
                <td className="whitespace-nowrap py-1.5 pl-2 text-right tabular-nums">{Number(l.debit) ? formatMoney(l.debit) : ""}</td>
                <td className="whitespace-nowrap py-1.5 pl-2 text-right tabular-nums">{Number(l.credit) ? formatMoney(l.credit) : ""}</td>
                <td className="whitespace-nowrap py-1.5 pl-2 text-right tabular-nums">{formatMoney(l.balance)}</td>
              </tr>
            ))}
            <tr className="border-t font-semibold"><td className="py-1.5 pr-2" colSpan={2}>{t("reports.closing")}</td>
              <td className="whitespace-nowrap py-1.5 pl-2 text-right tabular-nums">{formatMoney(d.total_debit)}</td>
              <td className="whitespace-nowrap py-1.5 pl-2 text-right tabular-nums">{formatMoney(d.total_credit)}</td>
              <td className="whitespace-nowrap py-1.5 pl-2 text-right tabular-nums">{formatMoney(d.closing)}</td></tr>
          </tbody>
        </table>
      </div>
      {d.lines.length === 0 && <p className="text-sm text-muted-foreground">{t("reports.noData")}</p>}
    </div>
  );
}
