import { useQuery } from "@tanstack/react-query";
import { FileDown } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DateInput } from "@/components/ui/date-input";
import { Field, FormError } from "@/components/ui/form";
import { Select } from "@/components/ui/input";
import { ExportButtons } from "@/components/ExportButtons";
import { Checkbox } from "@/components/ui/textarea";
import { api, download, type BalanceCategory, type BalanceSheetCompare, type BookYear } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";
import { CompareSide } from "./CompareSide";
import { LedgerCardPanel } from "./LedgerCardPanel";

const today = () => new Date().toISOString().slice(0, 10);

function Side({ title, cats, total, selected, onSelect }: {
  title: string; cats: BalanceCategory[]; total: string; selected: number | null; onSelect: (id: number) => void;
}) {
  const { t } = useTranslation();
  return (
    <section aria-label={title} className="grid content-start gap-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {cats.map((c) => (
        <div key={c.category} className="grid gap-1">
          <div className="flex justify-between border-b pb-1 text-sm font-medium"><span>{c.category}</span><span className="tabular-nums">{formatMoney(c.total)}</span></div>
          <ul className="grid">
            {c.accounts.map((a, i) => (
              <li key={a.account_id ?? `r${i}`}>
                {a.account_id ? (
                  <button type="button" onClick={() => onSelect(a.account_id!)} aria-pressed={selected === a.account_id}
                    className={cn("flex w-full justify-between gap-2 rounded px-2 py-1 text-left text-sm hover:bg-muted",
                                  selected === a.account_id && "bg-muted font-medium text-primary")}>
                    <span><span className="tabular-nums text-muted-foreground">{a.code}</span> {a.name}</span>
                    <span className="whitespace-nowrap tabular-nums">{formatMoney(a.amount)}</span>
                  </button>
                ) : (
                  <div className="flex justify-between gap-2 px-2 py-1 text-sm italic text-muted-foreground">
                    <span>{a.name}</span><span className="whitespace-nowrap tabular-nums">{formatMoney(a.amount)}</span>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
      <div className="flex justify-between border-t-2 pt-2 font-semibold"><span>{t("balance.total")}</span><span className="tabular-nums">{formatMoney(total)}</span></div>
    </section>
  );
}

export function BalancePage() {
  const { t } = useTranslation();
  const [asOf, setAsOf] = useState<string | null>(today());
  const [account, setAccount] = useState<number | null>(null);
  const [compare, setCompare] = useState(false);
  const years = useQuery({ queryKey: ["book-years"], queryFn: () => api<BookYear[]>("/book-years") });
  const [pdfYear, setPdfYear] = useState<number | null>(null);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const date = asOf ?? today();
  const q = useQuery({ queryKey: ["balance-sheet", date, compare], queryFn: () => api<BalanceSheetCompare>(`/reports/balance-sheet?as_of=${date}&compare=${compare}`) });
  const yearList = years.data ?? [];
  const pdfId = pdfYear ?? yearList.find((y) => !y.contains_today)?.id ?? yearList[0]?.id ?? null;
  const pdfName = yearList.find((y) => y.id === pdfId)?.name ?? "";
  const yearStart = yearList.find((y) => y.start_date <= date && date <= y.end_date)?.start_date ?? `${date.slice(0, 4)}-01-01`;
  const b = q.data;

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("balance.title")} {b && <span className="text-base font-normal text-muted-foreground">{formatDate(b.as_of)}</span>}</h1>
        <div className="w-44"><Field id="bal-date" label={t("reports.asOf")}><DateInput value={asOf} onChange={setAsOf} /></Field></div>
      </div>

      <Card>
        <CardContent className="flex flex-wrap items-end gap-3 pt-6">
          <div className="w-40"><Field id="pdf-year" label={t("balance.pdfYear")}>
            <Select value={pdfId ?? ""} onChange={(e) => setPdfYear(Number(e.target.value))}>
              {yearList.map((y) => <option key={y.id} value={y.id}>{y.name}</option>)}
            </Select>
          </Field></div>
          <Button disabled={!pdfId} onClick={() => { setPdfError(null); download(`/reports/annual.pdf?book_year_id=${pdfId}`, `jaaroverzicht-${pdfName}.pdf`).catch((e) => setPdfError(e.message)); }}>
            <FileDown /> {t("balance.pdf")}
          </Button>
          <p className="basis-full text-xs text-muted-foreground">{t("balance.pdfHint")}</p>
          <FormError message={pdfError} />
        </CardContent>
      </Card>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Checkbox id="bal-compare" label={t("compare.show")} checked={compare} onChange={setCompare} />
        <ExportButtons path={`/reports/balance-sheet?as_of=${date}`} name={`balans-${date}`} />
      </div>
      <FormError message={q.error?.message} />
      {b && !b.balanced && <FormError message={t("balance.notBalanced")} />}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card>
          <CardContent className="grid gap-8 pt-6 md:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
            {b && (b.previous ? <>
              <CompareSide title={t("balance.assets")} cats={b.assets} total={b.total_assets} previousTotal={b.previous.total_assets}
                currentLabel={formatDate(b.as_of)} previousLabel={formatDate(b.previous.as_of)} selected={account} onSelect={setAccount} />
              <CompareSide title={t("balance.liabilities")} cats={b.liabilities} total={b.total_liabilities} previousTotal={b.previous.total_liabilities}
                currentLabel={formatDate(b.as_of)} previousLabel={formatDate(b.previous.as_of)} selected={account} onSelect={setAccount} />
            </> : <>
              <Side title={t("balance.assets")} cats={b.assets} total={b.total_assets} selected={account} onSelect={setAccount} />
              <Side title={t("balance.liabilities")} cats={b.liabilities} total={b.total_liabilities} selected={account} onSelect={setAccount} />
            </>)}
          </CardContent>
        </Card>
        <Card className="self-start xl:sticky xl:top-4">
          <CardHeader><CardTitle>{t("balance.transactions")}</CardTitle></CardHeader>
          <CardContent>
            {account ? <LedgerCardPanel accountId={account} from={yearStart} to={date} />
                     : <p className="text-sm text-muted-foreground">{t("balance.selectAccount")}</p>}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
