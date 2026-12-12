import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FormError, FormSuccess } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Checkbox, Textarea } from "@/components/ui/textarea";
import { useDebounced } from "@/hooks/useDebounced";
import { api, fetchBlobUrl, fieldErrors, type InvoiceTemplate, type ReminderTemplate } from "@/lib/api";

const OPTIONS = ["show_sku", "show_unit", "show_discount", "show_reference", "show_supply_date", "show_terms"] as const;
type TplForm = Omit<InvoiceTemplate, "id">;
const NEW_TPL: TplForm = { name: "", is_default: false, primary_color: "#1f4e79", font_family: "Helvetica", show_logo: true,
  header_text: "", footer_text: "", options: { show_unit: true, show_discount: true, show_reference: true, show_supply_date: true } };

function LivePreview({ form }: { form: TplForm }) {
  const { t } = useTranslation();
  const key = useDebounced(JSON.stringify({ ...form, name: form.name || "Voorbeeld" }), 500);
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let cancelled = false;
    let created: string | null = null;
    fetchBlobUrl("/invoice-templates/preview", { method: "POST", json: JSON.parse(key) })
      .then((u) => { if (cancelled) URL.revokeObjectURL(u); else { created = u; setUrl(u); setError(null); } })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => { cancelled = true; if (created) window.setTimeout(() => URL.revokeObjectURL(created!), 1000); };
  }, [key]);
  return (
    <div className="grid gap-2">
      <p className="text-sm text-muted-foreground">{t("templates.previewHint")}</p>
      <FormError message={error} />
      {url ? <iframe title={t("templates.preview")} src={url} className="h-[75vh] w-full rounded-md border bg-white" />
           : !error && <p className="text-sm text-muted-foreground">{t("common.loading")}</p>}
    </div>
  );
}

function InvoiceTemplates({ canEdit }: { canEdit: boolean }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["invoice-templates"], queryFn: () => api<InvoiceTemplate[]>("/invoice-templates") });
  const [selected, setSelected] = useState<number | "new" | null>(null);
  const [form, setForm] = useState<TplForm | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (selected === null && list.data?.length) {
      const def = list.data.find((x) => x.is_default) ?? list.data[0];
      setSelected(def.id);
    }
  }, [list.data, selected]);
  useEffect(() => {
    if (selected === "new") setForm({ ...NEW_TPL });
    else if (selected !== null) {
      const tpl = list.data?.find((x) => x.id === selected);
      if (tpl) { const { id: _id, ...rest } = tpl; setForm(rest); }
    }
    setSaved(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected]);

  const save = useMutation({
    mutationFn: () => selected === "new"
      ? api<InvoiceTemplate>("/invoice-templates", { method: "POST", json: form })
      : api<InvoiceTemplate>(`/invoice-templates/${selected}`, { method: "PUT", json: form }),
    onSuccess: (tpl) => { qc.invalidateQueries({ queryKey: ["invoice-templates"] }); setSelected(tpl.id); setSaved(true); },
  });
  const errs = fieldErrors(save.error);
  if (!form) return <p>{t("common.loading")}</p>;
  const set = <K extends keyof TplForm>(k: K, v: TplForm[K]) => { setForm({ ...form, [k]: v }); setSaved(false); };

  return (
    <div className="grid gap-6 xl:grid-cols-[22rem_1fr]">
      <div className="grid content-start gap-4">
        <div className="flex gap-2">
          <Select aria-label={t("templates.tab")} value={selected ?? ""} onChange={(e) => setSelected(e.target.value === "new" ? "new" : Number(e.target.value))}>
            {list.data?.map((x) => <option key={x.id} value={x.id}>{x.name}{x.is_default ? ` (${t("templates.default").toLowerCase()})` : ""}</option>)}
            {selected === "new" && <option value="new">{t("templates.new")}</option>}
          </Select>
          {canEdit && <Button variant="outline" size="icon" aria-label={t("templates.new")} onClick={() => setSelected("new")}><Plus /></Button>}
        </div>
        <form className="grid gap-4" noValidate onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <fieldset disabled={!canEdit} className="grid gap-4">
            <FormError message={save.error && !Object.keys(errs).length ? save.error.message : null} />
            <FormSuccess message={saved ? t("settings.saved") : null} />
            <Field id="tp-name" label={t("templates.name")} error={errs.name}><Input value={form.name} onChange={(e) => set("name", e.target.value)} /></Field>
            <div className="grid grid-cols-2 gap-4">
              <Field id="tp-color" label={t("templates.color")} error={errs.primary_color}>
                <Input type="color" className="h-10 p-1" value={form.primary_color} onChange={(e) => set("primary_color", e.target.value)} />
              </Field>
              <Field id="tp-font" label={t("templates.font")} error={errs.font_family}>
                <Select value={form.font_family} onChange={(e) => set("font_family", e.target.value)}>
                  {["Helvetica", "Serif", "DejaVu Sans"].map((f) => <option key={f}>{f}</option>)}
                </Select>
              </Field>
            </div>
            <Checkbox id="tp-default" label={t("templates.isDefault")} checked={form.is_default} onChange={(v) => set("is_default", v)} />
            <Checkbox id="tp-logo" label={t("templates.showLogo")} checked={form.show_logo} onChange={(v) => set("show_logo", v)} />
            {OPTIONS.map((o) => (
              <Checkbox key={o} id={`tp-${o}`} label={t(`templates.options.${o}`)} checked={!!form.options[o]}
                        onChange={(v) => set("options", { ...form.options, [o]: v })} />
            ))}
            <Field id="tp-header" label={t("templates.header")} error={errs.header_text}><Textarea rows={2} value={form.header_text} onChange={(e) => set("header_text", e.target.value)} /></Field>
            <Field id="tp-footer" label={t("templates.footer")} error={errs.footer_text}><Textarea rows={2} value={form.footer_text} onChange={(e) => set("footer_text", e.target.value)} /></Field>
            {canEdit && <div><Button type="submit" disabled={save.isPending}>{t("common.save")}</Button></div>}
          </fieldset>
          {!canEdit && <p className="text-sm text-muted-foreground">{t("settings.readOnly")}</p>}
        </form>
      </div>
      <LivePreview form={form} />
    </div>
  );
}

function ReminderTemplateCard({ rt, canEdit }: { rt: ReminderTemplate; canEdit: boolean }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [f, setF] = useState(rt);
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: () => api<ReminderTemplate>(`/reminder-templates/${rt.level}`, { method: "PUT", json: {
      name: f.name, subject: f.subject, body: f.body, days_after_due: f.days_after_due } }),
    onSuccess: () => { setSaved(true); qc.invalidateQueries({ queryKey: ["reminder-templates"] }); },
  });
  const errs = fieldErrors(save.error);
  const set = <K extends keyof ReminderTemplate>(k: K, v: ReminderTemplate[K]) => { setF({ ...f, [k]: v }); setSaved(false); };
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2">{f.name} <Badge>{t(`invoices.reminderLevels.${rt.level}`)}</Badge></CardTitle></CardHeader>
      <CardContent>
        <form className="grid gap-4" noValidate onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <fieldset disabled={!canEdit} className="grid gap-4">
            <FormError message={save.error && !Object.keys(errs).length ? save.error.message : null} />
            <FormSuccess message={saved ? t("settings.saved") : null} />
            <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
              <Field id={`rt-name-${rt.level}`} label={t("templates.name")} error={errs.name}><Input value={f.name} onChange={(e) => set("name", e.target.value)} /></Field>
              <Field id={`rt-days-${rt.level}`} label={t("templates.days")} error={errs.days_after_due}>
                <Input inputMode="numeric" value={String(f.days_after_due)} onChange={(e) => set("days_after_due", Number(e.target.value.replace(/\D/g, "") || 0))} />
              </Field>
            </div>
            <Field id={`rt-subj-${rt.level}`} label={t("templates.subject")} error={errs.subject}><Input value={f.subject} onChange={(e) => set("subject", e.target.value)} /></Field>
            <Field id={`rt-body-${rt.level}`} label={t("templates.body")} error={errs.body}><Textarea rows={10} className="font-mono text-xs" value={f.body} onChange={(e) => set("body", e.target.value)} /></Field>
            {canEdit && <div><Button type="submit" disabled={save.isPending}>{t("common.save")}</Button></div>}
          </fieldset>
        </form>
      </CardContent>
    </Card>
  );
}

function ReminderTemplates({ canEdit }: { canEdit: boolean }) {
  const { t } = useTranslation();
  const list = useQuery({ queryKey: ["reminder-templates"], queryFn: () => api<ReminderTemplate[]>("/reminder-templates") });
  return (
    <div className="grid gap-4">
      {/* The hint contains literal {{ }} placeholders, so i18next interpolation is switched off for it. */}
      <p className="text-sm text-muted-foreground">{t("templates.reminderHint", { interpolation: { prefix: "[[[", suffix: "]]]" } })}</p>
      {list.data?.map((rt) => <ReminderTemplateCard key={rt.level} rt={rt} canEdit={canEdit} />)}
    </div>
  );
}

export function TemplatesPage() {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const canEdit = hasRole("admin");
  const [tab, setTab] = useState<"invoice" | "reminder">("invoice");
  return (
    <div className="grid gap-6">
      <div role="tablist" className="flex gap-2">
        <Button role="tab" aria-selected={tab === "invoice"} variant={tab === "invoice" ? "default" : "outline"} onClick={() => setTab("invoice")}>{t("templates.tab")}</Button>
        <Button role="tab" aria-selected={tab === "reminder"} variant={tab === "reminder" ? "default" : "outline"} onClick={() => setTab("reminder")}>{t("templates.reminderTab")}</Button>
      </div>
      {tab === "invoice" ? <InvoiceTemplates canEdit={canEdit} /> : <ReminderTemplates canEdit={canEdit} />}
    </div>
  );
}
