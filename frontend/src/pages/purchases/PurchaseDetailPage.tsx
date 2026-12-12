import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookCheck, FileDown, Paperclip, Pencil, Receipt, Trash2, Undo2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DateInput } from "@/components/ui/date-input";
import { ConfirmDialog, Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, FormError, FormSuccess } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { api, download, fieldErrors, upload, type LedgerAccount, type Purchase } from "@/lib/api";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import { formatQty, fromDecimal, toDecimal } from "@/pages/items/ItemsPage";
import { DocumentPreview } from "./DocumentPreview";
import { PurchaseBadges } from "./PurchasesPage";

const today = () => new Date().toISOString().slice(0, 10);

function PaymentForm({ inv, onDone }: { inv: Purchase; onDone: (i: Purchase) => void }) {
  const { t } = useTranslation();
  const [date, setDate] = useState<string | null>(today());
  const [amount, setAmount] = useState(fromDecimal(inv.open_amount));
  const [method, setMethod] = useState("bank");
  const [reference, setReference] = useState("");
  const save = useMutation({
    mutationFn: () => api<Purchase>(`/purchase-invoices/${inv.id}/payments`, { method: "POST", json: { payment_date: date, amount: toDecimal(amount), method, reference } }),
    onSuccess: onDone,
  });
  const errs = fieldErrors(save.error);
  return (
    <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }} noValidate>
      <FormError message={save.error && !Object.keys(errs).length ? save.error.message : null} />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="pp-date" label={t("invoices.payDate")} error={errs.payment_date}><DateInput value={date} onChange={setDate} /></Field>
        <Field id="pp-amount" label={t("invoices.amount")} error={errs.amount} hint={t("purchases.amountHint")}>
          <Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
        </Field>
        <Field id="pp-method" label={t("invoices.method")}>
          <Select value={method} onChange={(e) => setMethod(e.target.value)}>
            {["bank", "cash", "card", "other"].map((m) => <option key={m} value={m}>{t(`invoices.methods.${m}`)}</option>)}
          </Select>
        </Field>
        <Field id="pp-ref" label={t("invoices.payRef")} error={errs.reference}><Input value={reference} onChange={(e) => setReference(e.target.value)} /></Field>
      </div>
      <div className="flex justify-end"><Button type="submit" disabled={save.isPending}>{t("invoices.payment")}</Button></div>
    </form>
  );
}

export function PurchaseDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { hasRole } = useAuth();
  const canFinance = hasRole("admin", "boekhouder");
  const q = useQuery({ queryKey: ["purchase", id], queryFn: () => api<Purchase>(`/purchase-invoices/${id}`) });
  const accounts = useQuery({ queryKey: ["ledger-accounts"], queryFn: () => api<LedgerAccount[]>("/ledger-accounts") });
  const accName = new Map(accounts.data?.map((a) => [a.id, `${a.code} ${a.name}`]));
  const [dialog, setDialog] = useState<null | "book" | "delete" | "payment">(null);
  const [reverseId, setReverseId] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  useEffect(() => setNotice(null), [id]);

  const done = (i: Purchase, msg?: string) => {
    qc.setQueryData(["purchase", id], i);
    qc.invalidateQueries({ queryKey: ["purchases"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    setDialog(null); setReverseId(null); setNotice(msg ?? null);
  };
  const action = useMutation({ mutationFn: ({ path, method = "POST" }: { path: string; method?: string }) => api<Purchase>(path, { method }) });
  const attach = useMutation({ mutationFn: (f: File) => upload<Purchase>(`/purchase-invoices/${id}/document`, f), onSuccess: (i) => done(i) });

  const inv = q.data;
  if (q.isLoading || !inv) return <p>{q.error ? <FormError message={q.error.message} /> : t("common.loading")}</p>;
  const isConcept = inv.status === "concept";
  const isOpen = inv.status === "open" || inv.status === "partially_paid";
  const canAttach = canFinance && (isConcept || !inv.document_id);

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="grid gap-1">
          <h1 className="text-2xl font-semibold">{t("purchases.invoice")} {inv.supplier_invoice_number}</h1>
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <Link className="text-primary hover:underline" to={`/relaties/${inv.relation_id}`}>{inv.relation_name}</Link>
            <PurchaseBadges inv={inv} />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {isConcept && canFinance && <Button variant="outline" onClick={() => nav(`/inkoop/${inv.id}/bewerken`)}><Pencil /> {t("common.edit")}</Button>}
          {isConcept && canFinance && <Button variant="outline" onClick={() => setDialog("delete")}><Trash2 /> {t("purchases.deleteConcept")}</Button>}
          {isConcept && canFinance && <Button disabled={inv.problems.length > 0} onClick={() => setDialog("book")}><BookCheck /> {t("purchases.book")}</Button>}
          {isOpen && canFinance && <Button onClick={() => setDialog("payment")}><Receipt /> {t("invoices.payment")}</Button>}
          {inv.document_id && <Button variant="outline" onClick={() => download(`/purchase-invoices/${inv.id}/document`, "inkoopfactuur")}><FileDown /> {t("purchases.document")}</Button>}
        </div>
      </div>

      <FormSuccess message={notice} />
      <FormError message={action.error?.message ?? attach.error?.message} />
      {isConcept && inv.problems.length > 0 && (
        <div role="alert" className="rounded-md border border-warning/40 bg-warning/10 p-4 text-sm">
          <p className="font-medium">{t("purchases.problems")}</p>
          <ul className="mt-2 list-disc pl-5">{inv.problems.map((p) => <li key={p}>{p}</li>)}</ul>
        </div>
      )}
      {!isConcept && <p className="text-sm text-muted-foreground">{t("purchases.immutable")}</p>}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="grid content-start gap-6">
          <Card>
            <CardHeader><CardTitle>{t("purchases.lines")}</CardTitle></CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-muted-foreground"><tr>
                  <th className="py-2 font-medium">{t("purchases.l.description")}</th><th className="py-2 font-medium">{t("purchases.l.account")}</th>
                  <th className="py-2 text-right font-medium">{t("purchases.l.vatCode")}</th>
                  <th className="py-2 text-right font-medium">{t("purchases.l.net")}</th><th className="py-2 text-right font-medium">{t("purchases.l.vat")}</th>
                </tr></thead>
                <tbody>
                  {inv.lines.map((l) => (
                    <tr key={l.id} className="border-t align-top">
                      <td className="py-2">{l.description}{l.item_id && l.quantity && <span className="text-muted-foreground"> ({formatQty(l.quantity)}×)</span>}</td>
                      <td className="py-2">{accName.get(l.account_id) ?? l.account_id}</td>
                      <td className="py-2 text-right">{l.vat_code}{l.reverse_rate_code && <span className="text-muted-foreground"> / {l.reverse_rate_code}</span>}</td>
                      <td className="py-2 text-right tabular-nums">{formatMoney(l.net_amount)}</td>
                      <td className="py-2 text-right tabular-nums">{formatMoney(l.vat_amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <dl className="ml-auto mt-4 grid max-w-sm gap-1 text-sm">
                <div className="flex justify-between"><dt>{t("purchases.net")}</dt><dd className="tabular-nums">{formatMoney(inv.total_net)}</dd></div>
                <div className="flex justify-between"><dt>{t("purchases.vat")}</dt><dd className="tabular-nums">{formatMoney(inv.total_vat)}</dd></div>
                {Number(inv.total_reverse_vat) !== 0 && <div className="flex justify-between text-muted-foreground"><dt>{t("purchases.reverseVat")}</dt><dd className="tabular-nums">{formatMoney(inv.total_reverse_vat)}</dd></div>}
                <div className="flex justify-between border-t pt-1 font-semibold"><dt>{t("purchases.gross")}</dt><dd className="tabular-nums">{formatMoney(inv.total_gross)}</dd></div>
                {!isConcept && <>
                  <div className="flex justify-between text-muted-foreground"><dt>{t("purchases.paid")}</dt><dd className="tabular-nums">{formatMoney(-Number(inv.amount_paid) || 0)}</dd></div>
                  <div className="flex justify-between font-semibold"><dt>{t("purchases.open")}</dt><dd className="tabular-nums">{formatMoney(inv.open_amount)}</dd></div>
                </>}
              </dl>
            </CardContent>
          </Card>
          <div className="grid gap-6 md:grid-cols-2">
            <Card>
              <CardContent className="grid gap-1 pt-6 text-sm">
                <div className="flex justify-between"><span className="text-muted-foreground">{t("purchases.date")}</span><span>{formatDate(inv.invoice_date)}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">{t("purchases.due")}</span><span>{formatDate(inv.due_date)}</span></div>
                {inv.description && <div className="flex justify-between gap-2"><span className="text-muted-foreground">{t("purchases.description")}</span><span className="text-right">{inv.description}</span></div>}
                {inv.booked_at && <div className="flex justify-between"><span className="text-muted-foreground">{t("purchases.bookedAt")}</span><span>{formatDateTime(inv.booked_at)}</span></div>}
                {inv.journal_entry_id && <div className="flex justify-between"><span className="text-muted-foreground">{t("purchases.journalEntry")}</span>
                  <Link className="text-primary hover:underline" to={`/journaal?post=${inv.journal_entry_id}`}>{t("purchases.viewEntry")}</Link></div>}
              </CardContent>
            </Card>
            {!isConcept && (
              <Card>
                <CardHeader><CardTitle>{t("invoices.payments")}</CardTitle></CardHeader>
                <CardContent>
                  {inv.payments.length === 0 ? <p className="text-sm text-muted-foreground">{t("common.none")}</p> : (
                    <ul className="grid gap-2 text-sm">
                      {inv.payments.map((p) => {
                        const reversed = inv.payments.some((x) => x.reverses_payment_id === p.id);
                        return (
                          <li key={p.id} className="flex items-center justify-between gap-2 border-b pb-2">
                            <span>{formatDate(p.payment_date)} · {t(`invoices.methods.${p.method}`)}{p.reference && ` · ${p.reference}`}
                              {reversed && <span className="ml-1 text-muted-foreground">({t("invoices.reversed")})</span>}</span>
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
          </div>
        </div>

        <Card className="content-start self-start xl:sticky xl:top-4">
          <CardHeader><CardTitle>{t("purchases.document")}</CardTitle></CardHeader>
          <CardContent className="grid gap-3">
            {canAttach && (
              <div>
                <input ref={fileInput} type="file" accept="application/pdf,image/png,image/jpeg,image/webp" className="sr-only" id="pd-file"
                       onChange={(e) => { const f = e.target.files?.[0]; if (f) attach.mutate(f); }} />
                <Button type="button" variant="outline" disabled={attach.isPending} onClick={() => fileInput.current?.click()}>
                  <Paperclip /> {inv.document_id ? t("purchases.replace") : t("purchases.upload")}
                </Button>
              </div>
            )}
            {!inv.document_id && !canAttach && <p className="text-sm text-muted-foreground">{t("purchases.noDoc")}</p>}
            {(inv.document_id || canAttach) && <DocumentPreview file={null} invoiceId={inv.id} mime={inv.document_mime} version={inv.document_id} />}
          </CardContent>
        </Card>
      </div>

      <ConfirmDialog open={dialog === "book"} onOpenChange={(o) => !o && setDialog(null)} title={t("purchases.book")}
        message={t("purchases.bookConfirm")} confirmLabel={t("purchases.book")} busy={action.isPending}
        onConfirm={() => action.mutate({ path: `/purchase-invoices/${inv.id}/book` }, { onSuccess: (i) => done(i, t("purchases.booked", { number: i.supplier_invoice_number })), onError: () => setDialog(null) })} />
      <ConfirmDialog open={dialog === "delete"} onOpenChange={(o) => !o && setDialog(null)} title={t("purchases.deleteConcept")} destructive
        message={t("purchases.deleteConfirm")} confirmLabel={t("common.delete")} busy={action.isPending}
        onConfirm={() => action.mutate({ path: `/purchase-invoices/${inv.id}`, method: "DELETE" }, { onSuccess: () => { qc.invalidateQueries({ queryKey: ["purchases"] }); nav("/inkoop"); } })} />
      <ConfirmDialog open={reverseId !== null} onOpenChange={(o) => !o && setReverseId(null)} title={t("invoices.reverse")}
        message={t("invoices.reverseConfirm")} confirmLabel={t("invoices.reverse")} busy={action.isPending}
        onConfirm={() => action.mutate({ path: `/purchase-invoices/${inv.id}/payments/${reverseId}/reverse` }, { onSuccess: (i) => done(i) })} />
      <Dialog open={dialog === "payment"} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent title={t("invoices.payment")}><PaymentForm inv={inv} onDone={(i) => done(i, t("invoices.paymentSaved"))} /></DialogContent>
      </Dialog>
    </div>
  );
}
