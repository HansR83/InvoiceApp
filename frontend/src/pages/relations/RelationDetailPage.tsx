import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, FileDown, FilePlus, Mail, MessageSquare, Pencil, Phone, ShieldCheck, ShieldX, Trash2, UserX } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field, FormError } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, download, type Relation, type Timeline } from "@/lib/api";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";

const ICONS: Record<string, typeof Phone> = { call: Phone, email: Mail, meeting: Calendar, note: MessageSquare };

function Row({ label, value }: { label: string; value?: React.ReactNode }) {
  if (value === undefined || value === null || value === "") return null;
  return (
    <div className="grid grid-cols-[10rem_1fr] gap-2 py-1 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="break-words">{value}</dd>
    </div>
  );
}

function ActivityForm({ relationId }: { relationId: number }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [kind, setKind] = useState("note");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const m = useMutation({
    mutationFn: () => api(`/relations/${relationId}/activities`, { method: "POST", json: { kind, subject, body } }),
    onSuccess: () => { setSubject(""); setBody(""); qc.invalidateQueries({ queryKey: ["timeline", relationId] }); },
  });
  return (
    <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
      <FormError message={m.error?.message} />
      <div className="grid grid-cols-[10rem_1fr] gap-3">
        <Field id="act-kind" label={t("vat.kind")}>
          <Select value={kind} onChange={(e) => setKind(e.target.value)}>
            {["note", "call", "email", "meeting"].map((k) => <option key={k} value={k}>{t(`relations.kinds.${k}`)}</option>)}
          </Select>
        </Field>
        <Field id="act-subject" label={t("relations.subject")}><Input value={subject} onChange={(e) => setSubject(e.target.value)} /></Field>
      </div>
      <Field id="act-body" label={t("relations.body")}><Textarea rows={3} value={body} onChange={(e) => setBody(e.target.value)} /></Field>
      <Button type="submit" className="w-fit" disabled={m.isPending}>{t("relations.addActivity")}</Button>
    </form>
  );
}

export function RelationDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { hasRole } = useAuth();
  const canWrite = hasRole("admin", "boekhouder", "medewerker");
  const canAvg = hasRole("admin", "boekhouder");
  const rel = useQuery({ queryKey: ["relation", id], queryFn: () => api<Relation>(`/relations/${id}`) });
  const tl = useQuery({ queryKey: ["timeline", Number(id)], queryFn: () => api<Timeline>(`/relations/${id}/timeline`) });
  const [confirm, setConfirm] = useState<"anonymize" | "delete" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = (r?: Relation) => { if (r) qc.setQueryData(["relation", id], r); qc.invalidateQueries({ queryKey: ["relations"] }); qc.invalidateQueries({ queryKey: ["timeline", Number(id)] }); };
  const vies = useMutation({ mutationFn: () => api<Relation>(`/relations/${id}/vies-check`, { method: "POST" }), onSuccess: refresh, onError: (e) => setError(e.message) });
  const anon = useMutation({ mutationFn: () => api<Relation>(`/relations/${id}/anonymize`, { method: "POST" }), onSuccess: (r) => { setConfirm(null); refresh(r); }, onError: (e) => { setConfirm(null); setError(e.message); } });
  const del = useMutation({ mutationFn: () => api(`/relations/${id}`, { method: "DELETE" }), onSuccess: () => { refresh(); nav("/relaties"); }, onError: (e) => { setConfirm(null); setError(e.message); } });
  const delAct = useMutation({ mutationFn: (aid: number) => api(`/relations/${id}/activities/${aid}`, { method: "DELETE" }), onSuccess: () => refresh() });

  const r = rel.data;
  if (!r) return <p className="text-muted-foreground">{rel.isError ? rel.error.message : t("common.loading")}</p>;
  const b = tl.data?.balance;

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{r.name}</h1>
          <div className="mt-1 flex flex-wrap gap-1">
            {r.is_customer && <Badge>{t("relations.customer")}</Badge>}
            {r.is_supplier && <Badge>{t("relations.supplier")}</Badge>}
            <Badge>{t(`relations.types.${r.customer_type}`)}</Badge>
            {r.tags.map((tg) => <Badge key={tg}>#{tg}</Badge>)}
            {!r.is_active && <Badge tone="warning">{t("users.inactive")}</Badge>}
          </div>
        </div>
        {canWrite && !r.anonymized_at && <Button asChild variant="outline"><Link to={`/relaties/${r.id}/bewerken`}><Pencil /> {t("common.edit")}</Link></Button>}
        {canWrite && !r.anonymized_at && r.is_customer && r.is_active && <Button asChild><Link to={`/facturen/nieuw?relatie=${r.id}`}><FilePlus /> {t("invoices.newForRelation")}</Link></Button>}
        {hasRole("admin", "boekhouder") && !r.anonymized_at && r.is_supplier && r.is_active && <Button asChild variant="outline"><Link to={`/inkoop/nieuw?relatie=${r.id}`}><FilePlus /> {t("purchases.new")}</Link></Button>}
      </div>
      {r.anonymized_at && <p role="status" className="rounded-md border bg-muted p-3 text-sm">{t("relations.anonymized", { date: formatDate(r.anonymized_at) })}</p>}
      <FormError message={error} />

      <div className="grid gap-6 lg:grid-cols-[1fr_1fr]">
        <Card>
          <CardHeader><CardTitle>{t("settings.sections.company")}</CardTitle></CardHeader>
          <CardContent>
            <dl>
              <Row label={t("relations.f.code")} value={r.code} />
              <Row label={t("relations.f.email")} value={r.email && <a className="text-primary hover:underline" href={`mailto:${r.email}`}>{r.email}</a>} />
              <Row label={t("relations.f.invoice_email")} value={r.invoice_email} />
              <Row label={t("relations.f.phone")} value={r.phone && <a className="text-primary hover:underline" href={`tel:${r.phone}`}>{r.phone}</a>} />
              <Row label={t("relations.f.website")} value={r.website} />
              <Row label={t("relations.f.kvk_number")} value={r.kvk_number} />
              <Row label={t("relations.f.vat_number")} value={r.vat_number && (
                <span className="flex flex-wrap items-center gap-2">
                  {r.vat_number}
                  {r.vies_valid === true && <Badge tone="success"><ShieldCheck className="mr-1 h-3 w-3" />{t("relations.viesValid")}</Badge>}
                  {r.vies_valid === false && <Badge tone="destructive"><ShieldX className="mr-1 h-3 w-3" />{t("relations.viesInvalid")}</Badge>}
                  {r.vies_checked_at && <span className="text-xs text-muted-foreground">{t("relations.viesChecked", { date: formatDateTime(r.vies_checked_at) })}</span>}
                </span>
              )} />
              <Row label={t("relations.f.iban")} value={r.iban} />
              <Row label={t("relations.f.payment_term_days")} value={r.payment_term_days?.toString()} />
              {r.is_customer && <Row label={t("relations.f.language")} value={t(`relations.languages.${r.language}`)} />}
              {r.addresses.filter((a) => a.street || a.city).map((a) => (
                <Row key={a.id} label={t(`relations.${a.kind}`)} value={<>{a.street}<br />{a.postal_code} {a.city}{a.country !== "NL" && `, ${a.country}`}</>} />
              ))}
            </dl>
            {r.vat_number && canWrite && !r.anonymized_at && r.country !== "NL" && (
              <Button variant="outline" size="sm" className="mt-3" disabled={vies.isPending} onClick={() => { setError(null); vies.mutate(); }}>{t("relations.vies")}</Button>
            )}
            {r.notes && <p className="mt-4 whitespace-pre-wrap rounded-md bg-muted p-3 text-sm">{r.notes}</p>}
          </CardContent>
        </Card>
        <div className="grid content-start gap-6">
          <Card>
            <CardHeader><CardTitle>{t("relations.balance")}</CardTitle></CardHeader>
            <CardContent>
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <div><dt className="text-muted-foreground">{t("relations.receivable")}</dt><dd className="text-lg font-semibold">{formatMoney(b?.receivable_open)}</dd></div>
                <div><dt className="text-muted-foreground">{t("relations.overdue")}</dt><dd className="text-lg font-semibold">{formatMoney(b?.receivable_overdue)}</dd></div>
                <div><dt className="text-muted-foreground">{t("relations.payable")}</dt><dd className="text-lg font-semibold">{formatMoney(b?.payable_open)}</dd></div>
                <div><dt className="text-muted-foreground">{t("relations.invoicedYear")}</dt><dd className="text-lg font-semibold">{formatMoney(b?.invoiced_this_year)}</dd></div>
              </dl>
              <p className="mt-3 text-xs text-muted-foreground">{t("relations.balanceNote")}</p>
            </CardContent>
          </Card>
          {r.contacts.length > 0 && (
            <Card>
              <CardHeader><CardTitle>{t("relations.contacts")}</CardTitle></CardHeader>
              <CardContent>
                <ul className="grid gap-2 text-sm">
                  {r.contacts.map((c) => (
                    <li key={c.id}><span className="font-medium">{c.name}</span>{c.function && ` · ${c.function}`}<br />
                      <span className="text-muted-foreground">{[c.email, c.phone].filter(Boolean).join(" · ")}</span></li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
          {canAvg && (
            <Card>
              <CardHeader><CardTitle>{t("relations.avg")}</CardTitle></CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                <Button variant="outline" size="sm" onClick={() => download(`/relations/${r.id}/gdpr-export`, `avg-export-${r.id}.json`).catch((e) => setError(e.message))}><FileDown /> {t("relations.gdprExport")}</Button>
                {!r.anonymized_at && <Button variant="outline" size="sm" onClick={() => setConfirm("anonymize")}><UserX /> {t("relations.anonymize")}</Button>}
                {!r.has_financial_records
                  ? <Button variant="ghost" size="sm" onClick={() => setConfirm("delete")}><Trash2 /> {t("relations.delete")}</Button>
                  : <p className="text-xs text-muted-foreground">{t("relations.bewaarplicht")}</p>}
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      <Card>
        <CardHeader><CardTitle>{t("relations.timeline")}</CardTitle></CardHeader>
        <CardContent className="grid gap-6">
          {canWrite && !r.anonymized_at && <ActivityForm relationId={r.id} />}
          <ol className="grid gap-4 border-l pl-6">
            {tl.data?.items.map((i) => {
              const Icon = ICONS[i.type] ?? MessageSquare;
              return (
                <li key={`${i.type}-${i.id}`} className="relative">
                  <span className="absolute -left-[2.15rem] flex h-6 w-6 items-center justify-center rounded-full border bg-card"><Icon className="h-3 w-3" aria-hidden /></span>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-sm font-medium">{i.title}{i.amount && ` · ${formatMoney(i.amount)}`}</div>
                      <div className="text-xs text-muted-foreground">{t(`relations.kinds.${i.type}`, { defaultValue: i.type })} · {formatDateTime(i.occurred_at)}{i.user_email && ` · ${i.user_email}`}</div>
                      {i.body && <p className="mt-1 whitespace-pre-wrap text-sm">{i.body}</p>}
                    </div>
                    {i.editable && ["note", "call", "email", "meeting"].includes(i.type) && (
                      <Button variant="ghost" size="sm" aria-label={t("common.delete")} onClick={() => delAct.mutate(i.id)}><Trash2 /></Button>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        </CardContent>
      </Card>

      <ConfirmDialog open={confirm === "anonymize"} onOpenChange={(o) => !o && setConfirm(null)} title={t("relations.anonymize")}
                     message={t("relations.anonymizeConfirm")} confirmLabel={t("relations.anonymize")} destructive busy={anon.isPending} onConfirm={() => anon.mutate()} />
      <ConfirmDialog open={confirm === "delete"} onOpenChange={(o) => !o && setConfirm(null)} title={t("relations.delete")}
                     message={t("relations.deleteConfirm")} confirmLabel={t("relations.delete")} destructive busy={del.isPending} onConfirm={() => del.mutate()} />
    </div>
  );
}
