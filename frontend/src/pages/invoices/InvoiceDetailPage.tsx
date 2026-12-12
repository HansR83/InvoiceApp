import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, CheckCircle2, Eye, FileDown, Mail, Pencil, Receipt, Send, Trash2, Undo2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DateInput } from "@/components/ui/date-input";
import { ConfirmDialog, Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, FormError, FormSuccess } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Checkbox, Textarea } from "@/components/ui/textarea";
import { api, download, fetchBlobUrl, fieldErrors, type CompanySettings, type Invoice } from "@/lib/api";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import { formatQty, fromDecimal, toDecimal } from "@/pages/items/ItemsPage";
import { StatusBadges } from "./InvoicesPage";

const today = () => new Date().toISOString().slice(0, 10);

function PaymentForm({ inv, onDone }: { inv: Invoice; onDone: (i: Invoice) => void }) {
  const { t } = useTranslation();
  const [date, setDate] = useState<string | null>(today());
  const [amount, setAmount] = useState(fromDecimal(inv.open_amount));
  const [method, setMethod] = useState("bank");
  const [reference, setReference] = useState("");
  const save = useMutation({
    mutationFn: () => api<Invoice>(`/invoices/${inv.id}/payments`, { method: "POST", json: { payment_date: date, amount: toDecimal(amount), method, reference } }),
    onSuccess: onDone,
  });
  const errs = fieldErrors(save.error);
  return (
    <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }} noValidate>
      <FormError message={save.error && !Object.keys(errs).length ? save.error.message : null} />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="pay-date" label={t("invoices.payDate")} error={errs.payment_date}><DateInput value={date} onChange={setDate} /></Field>
        <Field id="pay-amount" label={t("invoices.amount")} error={errs.amount} hint={t("invoices.amountHint")}>
          <Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
        </Field>
        <Field id="pay-method" label={t("invoices.method")}>
          <Select value={method} onChange={(e) => setMethod(e.target.value)}>
            {["bank", "cash", "card", "other"].map((m) => <option key={m} value={m}>{t(`invoices.methods.${m}`)}</option>)}
          </Select>
        </Field>
        <Field id="pay-ref" label={t("invoices.payRef")} error={errs.reference}><Input value={reference} onChange={(e) => setReference(e.target.value)} /></Field>
      </div>
      <div className="flex justify-end"><Button type="submit" disabled={save.isPending}>{t("invoices.payment")}</Button></div>
    </form>
  );
}

function EmailForm({ inv, relationEmail, onDone }: { inv: Invoice; relationEmail: string; onDone: (i: Invoice) => void }) {
  const { t } = useTranslation();
  const [to, setTo] = useState(relationEmail);
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const send = useMutation({
    mutationFn: () => api<Invoice>(`/invoices/${inv.id}/email`, { method: "POST", json: { to: to || null, subject: subject || null, message: message || null } }),
    onSuccess: onDone,
  });
  const errs = fieldErrors(send.error);
  return (
    <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); send.mutate(); }} noValidate>
      <FormError message={send.error && !Object.keys(errs).length ? send.error.message : null} />
      <Field id="em-to" label={t("invoices.emailTo")} error={errs.to}><Input type="email" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
      <Field id="em-subject" label={t("templates.subject")} hint={t("invoices.emailDefaultHint")}><Input value={subject} onChange={(e) => setSubject(e.target.value)} /></Field>
      <Field id="em-msg" label={t("templates.body")} hint={t("invoices.emailDefaultHint")}><Textarea rows={5} value={message} onChange={(e) => setMessage(e.target.value)} /></Field>
      <div className="flex justify-end"><Button type="submit" disabled={send.isPending}><Send /> {t("invoices.email")}</Button></div>
    </form>
  );
}

function ReminderForm({ inv, onDone }: { inv: Invoice; onDone: (i: Invoice) => void }) {
  const { t } = useTranslation();
  const [level, setLevel] = useState(String(Math.min(inv.reminder_level + 1, 3)));
  const [byEmail, setByEmail] = useState(false);
  const send = useMutation({
    mutationFn: () => api<Invoice>(`/invoices/${inv.id}/reminders`, { method: "POST", json: { level: Number(level), send_email: byEmail } }),
    onSuccess: onDone,
  });
  return (
    <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); send.mutate(); }}>
      <FormError message={send.error?.message} />
      <Field id="rem-level" label={t("invoices.reminderLevel")}>
        <Select value={level} onChange={(e) => setLevel(e.target.value)}>
          {["1", "2", "3"].map((l) => <option key={l} value={l}>{t(`invoices.reminderLevels.${l}`)}</option>)}
        </Select>
      </Field>
      <Checkbox id="rem-email" label={t("invoices.byEmail")} checked={byEmail} onChange={setByEmail} />
      <p className="text-xs text-muted-foreground">{t("invoices.reminderHint")}</p>
      <div className="flex justify-end"><Button type="submit" disabled={send.isPending}><BellRing /> {t("invoices.sendReminder")}</Button></div>
    </form>
  );
}

function PdfPreview({ path, version }: { path: string; version: string }) {
  const { t } = useTranslation();
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let current: string | null = null;
    let cancelled = false;
    fetchBlobUrl(path).then((u) => { if (cancelled) URL.revokeObjectURL(u); else { current = u; setUrl(u); setError(null); } })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => { cancelled = true; if (current) URL.revokeObjectURL(current); };
  }, [path, version]);
  if (error) return <FormError message={error} />;
  if (!url) return <p className="text-sm text-muted-foreground">{t("common.loading")}</p>;
  return <iframe title={t("invoices.preview")} src={url} className="h-[80vh] w-full rounded-md border bg-white" />;
}

export function InvoiceDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { hasRole } = useAuth();
  const canDraft = hasRole("admin", "boekhouder", "medewerker");
  const canFinance = hasRole("admin", "boekhouder");
  const q = useQuery({ queryKey: ["invoice", id], queryFn: () => api<Invoice>(`/invoices/${id}`) });
  const company = useQuery({ queryKey: ["company"], queryFn: () => api<CompanySettings>("/settings/company") });
  const inv = q.data;
  const relation = useQuery({ queryKey: ["relation", inv?.relation_id], enabled: !!inv,
    queryFn: () => api<{ email: string; invoice_email: string }>(`/relations/${inv!.relation_id}`) });
  const [dialog, setDialog] = useState<null | "finalize" | "delete" | "payment" | "email" | "credit" | "reminder" | "markSent">(null);
  const [reverseId, setReverseId] = useState<number | null>(null);
  const [preview, setPreview] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  useEffect(() => { setNotice(null); setPreview(false); }, [id]);

  const done = (i: Invoice, msg?: string) => {
    qc.setQueryData(["invoice", id], i);
    qc.invalidateQueries({ queryKey: ["invoices"] });
    qc.invalidateQueries({ queryKey: ["overdue"] });
    setDialog(null); setReverseId(null); setNotice(msg ?? null);
  };
  const action = useMutation({
    mutationFn: ({ path, method = "POST" }: { path: string; method?: string }) => api<Invoice>(path, { method }),
  });

  if (q.isLoading || !inv) return <p>{q.error ? <FormError message={q.error.message} /> : t("common.loading")}</p>;
  const isConcept = inv.status === "concept";
  const isOpen = ["final", "sent", "partially_paid"].includes(inv.status);
  const refund = Number(inv.open_amount) < 0;
  const numberFormat = inv.kind === "credit" ? company.data?.credit_number_format : company.data?.invoice_number_format;

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="grid gap-1">
          <h1 className="text-2xl font-semibold">
            {inv.kind === "credit" ? t("invoices.credit") : t("invoices.invoice")} {inv.number ?? t("invoices.concept").toLowerCase()}
          </h1>
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <Link className="text-primary hover:underline" to={`/relaties/${inv.relation_id}`}>{inv.relation_name}</Link>
            <StatusBadges inv={inv} />
          </div>
          {inv.credited_invoice_id && (
            <p className="text-sm">{t("invoices.creditFor")} <Link className="text-primary hover:underline" to={`/facturen/${inv.credited_invoice_id}`}>{inv.credited_invoice_number}</Link></p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {isConcept && canDraft && <Button variant="outline" onClick={() => nav(`/facturen/${inv.id}/bewerken`)}><Pencil /> {t("common.edit")}</Button>}
          {isConcept && canDraft && <Button variant="outline" onClick={() => setDialog("delete")}><Trash2 /> {t("invoices.deleteConcept")}</Button>}
          {isConcept && canFinance && <Button disabled={inv.problems.length > 0} onClick={() => setDialog("finalize")}><CheckCircle2 /> {t("invoices.finalize")}</Button>}
          <Button variant="outline" onClick={() => setPreview(!preview)} aria-expanded={preview}><Eye /> {t("invoices.preview")}</Button>
          {!isConcept && <Button variant="outline" onClick={() => download(`/invoices/${inv.id}/pdf`, `${inv.number}.pdf`)}><FileDown /> {t("invoices.pdf")}</Button>}
          {!isConcept && canFinance && <Button variant="outline" onClick={() => setDialog("email")}><Mail /> {t("invoices.email")}</Button>}
          {inv.status === "final" && canFinance && <Button variant="outline" onClick={() => setDialog("markSent")}><Send /> {t("invoices.markSent")}</Button>}
          {(isOpen || refund) && canFinance && <Button onClick={() => setDialog("payment")}><Receipt /> {t("invoices.payment")}</Button>}
          {inv.kind === "invoice" && isOpen && canFinance && <Button variant="outline" onClick={() => setDialog("reminder")}><BellRing /> {t("invoices.sendReminder")}</Button>}
          {inv.kind === "invoice" && !isConcept && inv.status !== "credited" && canFinance &&
            <Button variant="outline" onClick={() => setDialog("credit")}><Undo2 /> {t("invoices.makeCredit")}</Button>}
        </div>
      </div>

      <FormSuccess message={notice} />
      <FormError message={action.error?.message} />
      {isConcept && inv.problems.length > 0 && (
        <div role="alert" className="rounded-md border border-warning/40 bg-warning/10 p-4 text-sm">
          <p className="font-medium">{t("invoices.problems")}</p>
          <ul className="mt-2 list-disc pl-5">{inv.problems.map((p) => <li key={p}>{p}</li>)}</ul>
          {inv.problems.some((p) => p.toLowerCase().includes("bedrijfsgegevens") || p.toLowerCase().includes("instellingen")) &&
            <Link to="/instellingen" className="mt-2 inline-block text-primary hover:underline">{t("settings.title")}</Link>}
        </div>
      )}
      {!isConcept && <p className="text-sm text-muted-foreground">{t("invoices.immutable")}</p>}
      {refund && <p className="font-medium text-warning">{t("invoices.refund", { amount: formatMoney(-Number(inv.open_amount)) })}</p>}

      {preview && <PdfPreview path={`/invoices/${inv.id}/pdf`} version={`${inv.status}-${inv.finalized_at}`} />}

      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <Card>
          <CardHeader><CardTitle>{t("invoices.lines")}</CardTitle></CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-muted-foreground"><tr>
                <th className="py-2 font-medium">{t("invoices.l.description")}</th><th className="py-2 text-right font-medium">{t("invoices.l.quantity")}</th>
                <th className="py-2 text-right font-medium">{t("invoices.l.price")}</th><th className="py-2 text-right font-medium">{t("invoices.l.vatCode")}</th>
                <th className="py-2 text-right font-medium">{t("invoices.l.net")}</th>
              </tr></thead>
              <tbody>
                {inv.lines.map((l) => (
                  <tr key={l.id} className="border-t align-top">
                    <td className="whitespace-pre-line py-2">{l.description}{Number(l.discount_percentage) > 0 && <span className="text-muted-foreground"> (−{fromDecimal(String(Number(l.discount_percentage)))}%)</span>}</td>
                    <td className="py-2 text-right tabular-nums">{formatQty(l.quantity)} {l.unit}</td>
                    <td className="py-2 text-right tabular-nums">{formatMoney(l.unit_price)}</td>
                    <td className="py-2 text-right">{l.vat_code}</td>
                    <td className="py-2 text-right tabular-nums">{formatMoney(l.net_amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <dl className="ml-auto mt-4 grid max-w-xs gap-1 text-sm">
              <div className="flex justify-between"><dt>{t("invoices.net")}</dt><dd className="tabular-nums">{formatMoney(inv.total_net)}</dd></div>
              <div className="flex justify-between"><dt>{t("invoices.vat")}</dt><dd className="tabular-nums">{formatMoney(inv.total_vat)}</dd></div>
              <div className="flex justify-between border-t pt-1 font-semibold"><dt>{t("invoices.gross")}</dt><dd className="tabular-nums">{formatMoney(inv.total_gross)}</dd></div>
              {!isConcept && inv.kind === "invoice" && <>
                {Number(inv.amount_credited) !== 0 && <div className="flex justify-between text-muted-foreground"><dt>{t("invoices.credited")}</dt><dd className="tabular-nums">{formatMoney(-Number(inv.amount_credited))}</dd></div>}
                <div className="flex justify-between text-muted-foreground"><dt>{t("invoices.paid")}</dt><dd className="tabular-nums">{formatMoney(-Number(inv.amount_paid))}</dd></div>
                <div className="flex justify-between font-semibold"><dt>{t("invoices.open")}</dt><dd className="tabular-nums">{formatMoney(inv.open_amount)}</dd></div>
              </>}
            </dl>
            {inv.vat_texts.map((tx) => <p key={tx} className="mt-2 text-xs text-muted-foreground">{tx}</p>)}
          </CardContent>
        </Card>

        <div className="grid content-start gap-6">
          <Card>
            <CardContent className="grid gap-1 pt-6 text-sm">
              <div className="flex justify-between"><span className="text-muted-foreground">{t("invoices.date")}</span><span>{formatDate(inv.invoice_date)}</span></div>
              {inv.supply_date && <div className="flex justify-between"><span className="text-muted-foreground">{t("invoices.supplyDate")}</span><span>{formatDate(inv.supply_date)}</span></div>}
              {inv.kind === "invoice" && <div className="flex justify-between"><span className="text-muted-foreground">{t("invoices.due")}</span><span>{formatDate(inv.due_date)} ({inv.payment_term_days} d.)</span></div>}
              {inv.reference && <div className="flex justify-between"><span className="text-muted-foreground">{t("invoices.reference")}</span><span>{inv.reference}</span></div>}
              {inv.finalized_at && <div className="flex justify-between"><span className="text-muted-foreground">{t("invoices.finalizedAt")}</span><span>{formatDateTime(inv.finalized_at)}</span></div>}
              {inv.sent_at && <div className="flex justify-between"><span className="text-muted-foreground">{t("invoices.sentAt")}</span><span>{formatDateTime(inv.sent_at)}</span></div>}
            </CardContent>
          </Card>

          {!isConcept && inv.kind === "invoice" && (
            <Card>
              <CardHeader><CardTitle>{t("invoices.payments")}</CardTitle></CardHeader>
              <CardContent>
                {inv.payments.length === 0 ? <p className="text-sm text-muted-foreground">{t("common.none")}</p> : (
                  <ul className="grid gap-2 text-sm">
                    {inv.payments.map((p) => {
                      const reversed = inv.payments.some((x) => x.reverses_payment_id === p.id);
                      return (
                        <li key={p.id} className="flex items-center justify-between gap-2 border-b pb-2">
                          <span>
                            {formatDate(p.payment_date)} · {t(`invoices.methods.${p.method}`)}{p.reference && ` · ${p.reference}`}
                            {reversed && <span className="ml-1 text-muted-foreground">({t("invoices.reversed")})</span>}
                          </span>
                          <span className="flex items-center gap-1">
                            <span className="whitespace-nowrap tabular-nums">{formatMoney(p.amount)}</span>
                            {canFinance && !p.reverses_payment_id && !reversed &&
                              <Button variant="ghost" size="icon" aria-label={`${t("invoices.reverse")} ${formatMoney(p.amount)}`} onClick={() => setReverseId(p.id)}><Undo2 /></Button>}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </CardContent>
            </Card>
          )}

          {inv.credit_notes.length > 0 && (
            <Card>
              <CardHeader><CardTitle>{t("invoices.creditNotes")}</CardTitle></CardHeader>
              <CardContent>
                <ul className="grid gap-2 text-sm">
                  {inv.credit_notes.map((c) => (
                    <li key={c.id} className="flex justify-between gap-2">
                      <Link className="text-primary hover:underline" to={`/facturen/${c.id}`}>{c.number ?? t("invoices.concept")}</Link>
                      <span className="whitespace-nowrap tabular-nums">{formatMoney(c.total_gross)}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}

          {inv.reminders.length > 0 && (
            <Card>
              <CardHeader><CardTitle>{t("invoices.reminders")}</CardTitle></CardHeader>
              <CardContent>
                <ul className="grid gap-2 text-sm">
                  {inv.reminders.map((r) => (
                    <li key={r.id} className="flex items-center justify-between gap-2">
                      <span>{formatDateTime(r.sent_at)} · {t(`invoices.reminderLevels.${r.level}`)}{r.emailed_to && ` · ${r.emailed_to}`}</span>
                      {r.document_id && <Button variant="ghost" size="icon" aria-label={`${t("invoices.pdf")} ${t(`invoices.reminderLevels.${r.level}`)}`}
                        onClick={() => download(`/documents/${r.document_id}`, "herinnering.pdf")}><FileDown /></Button>}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      <ConfirmDialog open={dialog === "finalize"} onOpenChange={(o) => !o && setDialog(null)} title={t("invoices.finalize")}
        message={t("invoices.finalizeConfirm", { format: numberFormat ?? "" })} confirmLabel={t("invoices.finalize")} busy={action.isPending}
        onConfirm={() => action.mutate({ path: `/invoices/${inv.id}/finalize` }, { onSuccess: (i) => done(i, t("invoices.finalized", { number: i.number })), onError: () => setDialog(null) })} />
      <ConfirmDialog open={dialog === "delete"} onOpenChange={(o) => !o && setDialog(null)} title={t("invoices.deleteConcept")} destructive
        message={t("invoices.deleteConfirm")} confirmLabel={t("common.delete")} busy={action.isPending}
        onConfirm={() => action.mutate({ path: `/invoices/${inv.id}`, method: "DELETE" }, { onSuccess: () => { qc.invalidateQueries({ queryKey: ["invoices"] }); nav("/facturen"); } })} />
      <ConfirmDialog open={dialog === "markSent"} onOpenChange={(o) => !o && setDialog(null)} title={t("invoices.markSent")}
        message={t("invoices.markSentConfirm")} confirmLabel={t("invoices.markSent")} busy={action.isPending}
        onConfirm={() => action.mutate({ path: `/invoices/${inv.id}/mark-sent` }, { onSuccess: (i) => done(i) })} />
      <ConfirmDialog open={dialog === "credit"} onOpenChange={(o) => !o && setDialog(null)} title={t("invoices.makeCredit")}
        message={t("invoices.creditConfirm")} confirmLabel={t("invoices.makeCredit")} busy={action.isPending}
        onConfirm={() => action.mutate({ path: `/invoices/${inv.id}/credit` }, { onSuccess: (c) => { qc.invalidateQueries({ queryKey: ["invoices"] }); setDialog(null); nav(`/facturen/${c.id}/bewerken`); } })} />
      <ConfirmDialog open={reverseId !== null} onOpenChange={(o) => !o && setReverseId(null)} title={t("invoices.reverse")}
        message={t("invoices.reverseConfirm")} confirmLabel={t("invoices.reverse")} busy={action.isPending}
        onConfirm={() => action.mutate({ path: `/invoices/${inv.id}/payments/${reverseId}/reverse` }, { onSuccess: (i) => done(i) })} />

      <Dialog open={dialog === "payment"} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent title={t("invoices.payment")}><PaymentForm inv={inv} onDone={(i) => done(i, t("invoices.paymentSaved"))} /></DialogContent>
      </Dialog>
      <Dialog open={dialog === "email"} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent title={t("invoices.email")}>
          <EmailForm inv={inv} relationEmail={relation.data?.invoice_email || relation.data?.email || ""} onDone={(i) => done(i, t("invoices.emailed"))} />
        </DialogContent>
      </Dialog>
      <Dialog open={dialog === "reminder"} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent title={t("invoices.sendReminder")}><ReminderForm inv={inv} onDone={(i) => done(i, t("invoices.reminderSaved"))} /></DialogContent>
      </Dialog>
    </div>
  );
}
