import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle, Lock, LockOpen, Plus, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DateInput } from "@/components/ui/date-input";
import { ConfirmDialog, Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, FormError, FormSuccess } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { api, fieldErrors, type BookYear, type BookYearDetail, type VatPeriod } from "@/lib/api";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

type Freq = "month" | "quarter" | "year";

function addDays(iso: string, n: number) {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
function addYear(iso: string) {
  return `${Number(iso.slice(0, 4)) + 1}${iso.slice(4)}`;
}

function NewYearDialog({ open, onOpenChange, years, onDone }: { open: boolean; onOpenChange: (o: boolean) => void; years: BookYear[]; onDone: (y: BookYearDetail) => void }) {
  const { t } = useTranslation();
  const last = years[0];
  const defStart = last ? addDays(last.end_date, 1) : `${new Date().getFullYear()}-01-01`;
  const [start, setStart] = useState<string | null>(defStart);
  const [end, setEnd] = useState<string | null>(addDays(addYear(defStart), -1));
  const [name, setName] = useState("");
  const [freq, setFreq] = useState<Freq>("quarter");
  useEffect(() => { if (open) { setStart(defStart); setEnd(addDays(addYear(defStart), -1)); setName(""); } }, [open, defStart]);
  const save = useMutation({
    mutationFn: () => api<BookYearDetail>("/book-years", { method: "POST", json: { start_date: start, end_date: end, name: name.trim() || null, vat_frequency: freq } }),
    onSuccess: (y) => { onDone(y); onOpenChange(false); },
  });
  const errs = fieldErrors(save.error);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={t("years.new")} description={t("years.hint")}>
        <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <FormError message={save.error && !Object.keys(errs).length ? save.error.message : null} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="ny-start" label={t("years.start")} error={errs.start_date}><DateInput value={start} onChange={setStart} /></Field>
            <Field id="ny-end" label={t("years.end")} error={errs.end_date}><DateInput value={end} onChange={setEnd} /></Field>
          </div>
          <Field id="ny-name" label={t("years.name")} hint={t("years.nameHint")} error={errs.name}><Input value={name} onChange={(e) => setName(e.target.value)} maxLength={40} /></Field>
          <Field id="ny-freq" label={t("years.vatFrequency")}>
            <Select value={freq} onChange={(e) => setFreq(e.target.value as Freq)}>
              {(["month", "quarter", "year"] as const).map((f) => <option key={f} value={f}>{t(`years.frequencies.${f}`)}</option>)}
            </Select>
          </Field>
          <div className="flex justify-end"><Button type="submit" disabled={save.isPending}><Plus /> {t("years.new")}</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ReasonDialog({ open, onOpenChange, title, hint, path, onDone }: { open: boolean; onOpenChange: (o: boolean) => void; title: string; hint: string; path: string; onDone: () => void }) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  useEffect(() => { if (open) setReason(""); }, [open]);
  const save = useMutation({ mutationFn: () => api(path, { method: "POST", json: { reason } }), onSuccess: () => { onDone(); onOpenChange(false); } });
  const errs = fieldErrors(save.error);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={title} description={hint}>
        <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <FormError message={save.error && !errs.reason ? save.error.message : null} />
          <Field id="reopen-reason" label={t("years.reason")} error={errs.reason}><Input value={reason} onChange={(e) => setReason(e.target.value)} required minLength={5} maxLength={300} /></Field>
          <div className="flex justify-end"><Button type="submit" disabled={save.isPending}><LockOpen /> {t("years.reopen")}</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function VatPeriodsTable({ periods, onChanged }: { periods: VatPeriod[]; onChanged: () => void }) {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const finance = hasRole("admin", "boekhouder");
  const admin = hasRole("admin");
  const [filing, setFiling] = useState<VatPeriod | null>(null);
  const [reopening, setReopening] = useState<VatPeriod | null>(null);
  const file = useMutation({
    mutationFn: (p: VatPeriod) => api(`/vat-periods/${p.id}/file`, { method: "POST" }),
    onSuccess: () => { setFiling(null); onChanged(); },
  });
  return (
    <div className="grid gap-3">
      <FormError message={file.error?.message} />
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left"><tr>
            <th className="p-2 font-medium">{t("years.period")}</th><th className="p-2 font-medium">{t("reports.from")}</th>
            <th className="p-2 font-medium">{t("reports.to")}</th><th className="p-2 font-medium">Status</th><th className="p-2" />
          </tr></thead>
          <tbody>
            {periods.map((p) => (
              <tr key={p.id} className="border-t">
                <td className="p-2 font-medium">{p.label}</td>
                <td className="whitespace-nowrap p-2">{formatDate(p.start_date)}</td>
                <td className="whitespace-nowrap p-2">{formatDate(p.end_date)}</td>
                <td className="p-2">
                  {p.status === "filed"
                    ? <span title={p.filed_at ? formatDateTime(p.filed_at) : undefined}><Badge tone="success">{t("years.filed")}</Badge></span>
                    : <Badge>{p.ended ? t("years.notFiled") : t("years.notEnded")}</Badge>}
                </td>
                <td className="p-2">
                  <div className="flex flex-wrap justify-end gap-2">
                    <Button asChild variant="link" size="sm" className="h-auto px-1"><Link to={`/btw?periode=${p.id}`}>{t("years.showReturn")}</Link></Button>
                    {finance && p.status === "open" && p.ended && (
                      <Button size="sm" variant="outline" onClick={() => setFiling(p)}><Lock /> {t("years.markFiled")}</Button>
                    )}
                    {admin && p.status === "filed" && (
                      <Button size="sm" variant="outline" onClick={() => setReopening(p)}><LockOpen /> {t("years.reopenPeriod")}</Button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ConfirmDialog open={!!filing} onOpenChange={(o) => !o && setFiling(null)} title={t("years.markFiled")}
        message={filing ? t("years.fileConfirm", { label: filing.label }) : ""} confirmLabel={t("years.markFiled")}
        busy={file.isPending} onConfirm={() => filing && file.mutate(filing)} />
      <ReasonDialog open={!!reopening} onOpenChange={(o) => !o && setReopening(null)} title={`${t("years.reopenPeriod")}: ${reopening?.label ?? ""}`}
        hint={t("years.reopenPeriodHint")} path={`/vat-periods/${reopening?.id}/reopen`} onDone={onChanged} />
    </div>
  );
}

function FrequencyForm({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const [from, setFrom] = useState<string | null>(null);
  const [freq, setFreq] = useState<Freq>("month");
  const [ok, setOk] = useState(false);
  const save = useMutation({
    mutationFn: () => api("/vat-periods/frequency", { method: "POST", json: { start_date: from, frequency: freq } }),
    onSuccess: () => { setOk(true); onDone(); },
  });
  const errs = fieldErrors(save.error);
  return (
    <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setOk(false); save.mutate(); }}>
      <div className="w-44"><Field id="fq-from" label={t("years.frequencyFrom")} error={errs.start_date}><DateInput value={from} onChange={setFrom} /></Field></div>
      <div className="w-36"><Field id="fq-freq" label={t("years.vatFrequency")}>
        <Select value={freq} onChange={(e) => setFreq(e.target.value as Freq)}>
          {(["month", "quarter", "year"] as const).map((f) => <option key={f} value={f}>{t(`years.frequencies.${f}`)}</option>)}
        </Select>
      </Field></div>
      <Button type="submit" variant="outline" disabled={save.isPending || !from}>{t("years.changeFrequency")}</Button>
      <div className="basis-full"><FormError message={save.error && !errs.start_date ? save.error.message : null} /><FormSuccess message={ok ? t("years.frequencySaved") : null} /></div>
    </form>
  );
}

function YearDetail({ id, onChanged }: { id: number; onChanged: () => void }) {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const admin = hasRole("admin");
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["book-year", id], queryFn: () => api<BookYearDetail>(`/book-years/${id}`) });
  const [confirmClose, setConfirmClose] = useState(false);
  const [reopen, setReopen] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["book-year"] }); qc.invalidateQueries({ queryKey: ["vat-periods"] }); onChanged(); };
  const close = useMutation({
    mutationFn: () => api<BookYearDetail>(`/book-years/${id}/close`, { method: "POST" }),
    onSuccess: (y) => { setConfirmClose(false); setNotice(t("years.closed", { name: y.name })); refresh(); },
  });
  useEffect(() => setNotice(null), [id]);
  const y = q.data;
  if (!y) return <FormError message={q.error?.message} />;
  const allOk = y.checklist.every((c) => c.ok);
  return (
    <div className="grid gap-6">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 space-y-0">
          <div className="grid gap-1">
            <CardTitle className="flex items-center gap-2">{t("years.single")} {y.name}
              <Badge tone={y.status === "closed" ? "success" : "default"}>{t(`years.statuses.${y.status}`)}</Badge></CardTitle>
            <p className="text-sm text-muted-foreground">{formatDate(y.start_date)} t/m {formatDate(y.end_date)}</p>
          </div>
          <div className="text-right"><div className="text-xs text-muted-foreground">{t("years.result")}</div>
            <div className="text-lg font-semibold tabular-nums">{formatMoney(y.result)}</div></div>
        </CardHeader>
        <CardContent className="grid gap-4">
          <FormSuccess message={notice} />
          <FormError message={close.error?.message} />
          {y.status === "closed" ? (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-muted-foreground">
                {t("years.closedOn", { date: formatDateTime(y.closed_at), user: y.closed_by ?? "—" })}
                {y.closing_entry_id && <> · <Link className="text-primary hover:underline" to={`/journaal?post=${y.closing_entry_id}`}>{t("years.closingEntry")}</Link></>}
              </p>
              {admin && <Button variant="outline" onClick={() => setReopen(true)}><LockOpen /> {t("years.reopen")}</Button>}
            </div>
          ) : (
            <>
              <h3 className="font-medium">{t("years.checklist")}</h3>
              <ul className="grid gap-2">
                {y.checklist.map((c) => (
                  <li key={c.key} className="flex items-start gap-2 text-sm">
                    {c.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-label="in orde" />
                          : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-destructive" aria-label="niet in orde" />}
                    <span>
                      <span className={cn(!c.ok && "font-medium")}>{c.label}</span>
                      {c.detail && <span className="text-muted-foreground"> · {c.detail}</span>}
                      {c.link && !c.ok && <> · <Link className="text-primary hover:underline" to={c.link}>bekijken</Link></>}
                    </span>
                  </li>
                ))}
              </ul>
              {admin
                ? <div><Button disabled={!allOk} onClick={() => setConfirmClose(true)}><Lock /> {t("years.close")}</Button></div>
                : <p className="text-sm text-muted-foreground">{t("years.adminOnly")}</p>}
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>{t("years.vatPeriods")}</CardTitle></CardHeader>
        <CardContent className="grid gap-4">
          {y.vat_periods.length ? <VatPeriodsTable periods={y.vat_periods} onChanged={refresh} /> : <p className="text-sm text-muted-foreground">{t("reports.noData")}</p>}
          {admin && <FrequencyForm onDone={refresh} />}
        </CardContent>
      </Card>

      {y.opening_balance && (
        <Card>
          <CardHeader><CardTitle>{t("years.opening")}</CardTitle><p className="text-sm text-muted-foreground">{t("years.openingHint")}</p></CardHeader>
          <CardContent className="grid gap-6 md:grid-cols-2">
            {([["balance.assets", y.opening_balance.assets, y.opening_balance.total_assets], ["balance.liabilities", y.opening_balance.liabilities, y.opening_balance.total_liabilities]] as const).map(([title, cats, total]) => (
              <section key={title} className="grid content-start gap-1 text-sm">
                <h3 className="font-medium">{t(title)}</h3>
                {cats.flatMap((c) => c.accounts).filter((a) => Number(a.amount)).map((a, i) => (
                  <div key={a.account_id ?? `r${i}`} className="flex justify-between gap-2"><span>{a.code && <span className="text-muted-foreground">{a.code} </span>}{a.name}</span><span className="tabular-nums">{formatMoney(a.amount)}</span></div>
                ))}
                <div className="flex justify-between border-t pt-1 font-semibold"><span>{t("balance.total")}</span><span className="tabular-nums">{formatMoney(total)}</span></div>
              </section>
            ))}
          </CardContent>
        </Card>
      )}

      <ConfirmDialog open={confirmClose} onOpenChange={setConfirmClose} title={t("years.close")} message={t("years.closeConfirm", { name: y.name })}
        confirmLabel={t("years.close")} busy={close.isPending} onConfirm={() => close.mutate()} />
      <ReasonDialog open={reopen} onOpenChange={setReopen} title={`${t("years.reopen")}: ${y.name}`} hint={t("years.reopenHint")}
        path={`/book-years/${id}/reopen`} onDone={() => { setNotice(t("years.reopened", { name: y.name })); refresh(); }} />
    </div>
  );
}

export function BookYearsPage() {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["book-years"], queryFn: () => api<BookYear[]>("/book-years") });
  const [selected, setSelected] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const years = q.data ?? [];
  const current = selected ?? years.find((y) => y.contains_today)?.id ?? years[0]?.id ?? null;
  const reload = () => qc.invalidateQueries({ queryKey: ["book-years"] });
  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="grid max-w-2xl gap-1"><h1 className="text-2xl font-semibold">{t("years.title")}</h1><p className="text-sm text-muted-foreground">{t("years.hint")}</p></div>
        {hasRole("admin", "boekhouder") && <Button onClick={() => setCreating(true)}><Plus /> {t("years.new")}</Button>}
      </div>
      <FormError message={q.error?.message} />
      <div className="grid gap-6 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <nav aria-label={t("years.title")} className="grid content-start gap-1">
          {years.map((y) => (
            <button key={y.id} type="button" onClick={() => setSelected(y.id)} aria-current={current === y.id ? "true" : undefined}
              className={cn("grid gap-0.5 rounded-md border px-3 py-2 text-left text-sm hover:bg-muted", current === y.id && "border-primary bg-muted")}>
              <span className="flex items-center justify-between gap-2 font-medium">
                <span className="flex items-center gap-1.5">{y.status === "closed" ? <Lock className="h-3.5 w-3.5" aria-hidden /> : <Circle className="h-3.5 w-3.5 text-muted-foreground" aria-hidden />}{y.name}</span>
                <span className="text-xs font-normal text-muted-foreground">{y.contains_today ? t("years.current") : t(`years.statuses.${y.status}`)}</span>
              </span>
              <span className="text-xs text-muted-foreground">{formatDate(y.start_date)} t/m {formatDate(y.end_date)}</span>
              <span className="text-xs tabular-nums">{t("years.result")}: {formatMoney(y.result)}</span>
            </button>
          ))}
          {q.isSuccess && years.length === 0 && <p className="text-sm text-muted-foreground">{t("reports.noData")}</p>}
        </nav>
        {current && <YearDetail id={current} onChanged={reload} />}
      </div>
      <NewYearDialog open={creating} onOpenChange={setCreating} years={years} onDone={(y) => { reload(); setSelected(y.id); }} />
    </div>
  );
}
