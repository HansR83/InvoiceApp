import { useTranslation } from "react-i18next";
import type { CompareCategory } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

/** One side of a P&L or balance sheet, with a current and a previous-year column. */
export function CompareSide({ title, cats, total, previousTotal, currentLabel, previousLabel, selected, onSelect }: {
  title: string; cats: CompareCategory[]; total: string; previousTotal: string; currentLabel: string; previousLabel: string;
  selected?: number | null; onSelect?: (id: number) => void;
}) {
  const { t } = useTranslation();
  const num = "whitespace-nowrap px-2 py-1 text-right tabular-nums";
  return (
    <section aria-label={title} className="min-w-0">
      <table className="w-full text-sm">
        <thead>
          <tr><th className="pb-2 text-left text-lg font-semibold">{title}</th>
            <th className="w-28 px-2 pb-2 text-right text-xs font-medium text-muted-foreground">{currentLabel}</th>
            <th className="w-28 px-2 pb-2 text-right text-xs font-medium text-muted-foreground">{previousLabel}</th></tr>
        </thead>
        {cats.map((c) => (
          <tbody key={c.category}>
            <tr className="border-b font-medium"><td className="pt-3 pb-1">{c.category}</td>
              <td className={cn(num, "pt-3")}>{formatMoney(c.total)}</td><td className={cn(num, "pt-3 text-muted-foreground")}>{formatMoney(c.previous_total)}</td></tr>
            {c.accounts.filter((a) => a.account_id || Number(a.amount) || Number(a.previous)).map((a, i) => {
              const clickable = !!(a.account_id && onSelect);
              return (
                <tr key={a.account_id ?? `r${i}`} className={cn(clickable && "cursor-pointer hover:bg-muted", selected && selected === a.account_id && "bg-muted text-primary")}
                  onClick={clickable ? () => onSelect!(a.account_id!) : undefined}>
                  <td className="px-2 py-1">
                    {clickable
                      ? <button type="button" className="text-left" aria-pressed={selected === a.account_id} onClick={(e) => { e.stopPropagation(); onSelect!(a.account_id!); }}>
                          <span className="text-muted-foreground">{a.code}</span> {a.name}</button>
                      : <span className={cn(!a.account_id && "italic text-muted-foreground")}>{a.code && <span className="text-muted-foreground">{a.code} </span>}{a.name}</span>}
                  </td>
                  <td className={num}>{formatMoney(a.amount)}</td>
                  <td className={cn(num, "text-muted-foreground")}>{formatMoney(a.previous) || "—"}</td>
                </tr>
              );
            })}
          </tbody>
        ))}
        <tbody>
          <tr className="border-t-2 font-semibold"><td className="pt-2">{t("reports.total")}</td>
            <td className={cn(num, "pt-2")}>{formatMoney(total)}</td><td className={cn(num, "pt-2 text-muted-foreground")}>{formatMoney(previousTotal)}</td></tr>
        </tbody>
      </table>
    </section>
  );
}
