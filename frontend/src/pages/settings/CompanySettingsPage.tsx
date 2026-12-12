import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/auth/AuthProvider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FormError, FormSuccess } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Checkbox, Textarea } from "@/components/ui/textarea";
import { api, fieldErrors, upload, type CompanySettings, type LegalForm } from "@/lib/api";

const LEGAL: LegalForm[] = ["eenmanszaak", "vof", "maatschap", "bv", "nv", "stichting", "vereniging", "anders"];
type Form = Omit<CompanySettings, "has_logo" | "updated_at" | "missing_for_invoicing">;

function useNumberPreview(fmt: string) {
  return useQuery({
    queryKey: ["number-preview", fmt],
    queryFn: () => api<{ examples: string[] }>(`/settings/number-preview?fmt=${encodeURIComponent(fmt)}`),
    enabled: fmt.length > 0,
    retry: false,
  });
}

function Logo({ canEdit, hasLogo }: { canEdit: boolean; hasLogo: boolean }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const refresh = () => { setVersion((v) => v + 1); qc.invalidateQueries({ queryKey: ["company"] }); };
  return (
    <Card>
      <CardHeader><CardTitle>{t("settings.logo")}</CardTitle></CardHeader>
      <CardContent className="grid gap-3">
        <FormError message={error} />
        {hasLogo && <img src={`/api/settings/company/logo?v=${version}`} alt={t("settings.logo")} className="max-h-24 w-fit rounded border bg-white p-2" />}
        {canEdit && (
          <div className="flex flex-wrap gap-2">
            <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" id="logo-file"
                   onChange={async (e) => {
                     const f = e.target.files?.[0];
                     if (!f) return;
                     setError(null);
                     try { await upload("/settings/company/logo", f); refresh(); } catch (err) { setError((err as Error).message); }
                     e.target.value = "";
                   }} />
            <Button variant="outline" onClick={() => input.current?.click()}>{t("settings.logoUpload")}</Button>
            {hasLogo && <Button variant="ghost" onClick={async () => { await api("/settings/company/logo", { method: "DELETE" }); refresh(); }}>{t("settings.logoRemove")}</Button>}
          </div>
        )}
        <p className="text-xs text-muted-foreground">{t("settings.logoHint")}</p>
      </CardContent>
    </Card>
  );
}

export function CompanySettingsPage() {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const canEdit = hasRole("admin");
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["company"], queryFn: () => api<CompanySettings>("/settings/company") });
  const [form, setForm] = useState<Form | null>(null);
  useEffect(() => { if (q.data && !form) setForm(q.data); }, [q.data, form]);
  const save = useMutation({
    mutationFn: (f: Form) => api<CompanySettings>("/settings/company", { method: "PUT", json: { ...f, email: f.email || null } }),
    onSuccess: (d) => { qc.setQueryData(["company"], d); setForm(d); },
  });
  const inv = useNumberPreview(form?.invoice_number_format ?? "");
  const cred = useNumberPreview(form?.credit_number_format ?? "");
  if (!form) return <p className="text-muted-foreground">{t("common.loading")}</p>;

  const errs = fieldErrors(save.error);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm({ ...form, [k]: v });
  const text = (k: keyof Form, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <Field id={`c-${k}`} label={t(`settings.f.${k}`)} error={errs[k]}>
      <Input value={String(form[k] ?? "")} disabled={!canEdit} onChange={(e) => set(k, e.target.value as never)} {...props} />
    </Field>
  );
  const missing = q.data?.missing_for_invoicing ?? [];
  const generalError = errs[""] ?? (save.error && Object.keys(errs).length === 0 ? save.error.message : null);

  return (
    <form className="grid gap-6" noValidate onSubmit={(e) => { e.preventDefault(); save.mutate(form); }}>
      {!canEdit && <p className="text-sm text-muted-foreground">{t("settings.readOnly")}</p>}
      {missing.length > 0 && <div role="status" className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm">{t("settings.missing", { fields: missing.join(", ") })}</div>}
      <FormError message={generalError} />
      <FormSuccess message={save.isSuccess ? t("settings.saved") : null} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>{t("settings.sections.company")}</CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            {text("name", { required: true })}
            <Field id="c-legal_form" label={t("settings.f.legal_form")}>
              <Select value={form.legal_form} disabled={!canEdit} onChange={(e) => set("legal_form", e.target.value as LegalForm)}>
                {LEGAL.map((l) => <option key={l} value={l}>{t(`settings.legal.${l}`)}</option>)}
              </Select>
            </Field>
            {text("street")}
            <div className="grid grid-cols-[1fr_2fr] gap-3">{text("postal_code")}{text("city")}</div>
            {text("country", { maxLength: 2 })}
          </CardContent>
        </Card>
        <div className="grid gap-6">
          <Card>
            <CardHeader><CardTitle>{t("settings.sections.finance")}</CardTitle></CardHeader>
            <CardContent className="grid gap-4">
              {text("kvk_number", { inputMode: "numeric", maxLength: 8 })}
              {text("vat_number", { placeholder: "NL123456789B01" })}
              <div className="grid grid-cols-[2fr_1fr] gap-3">{text("iban")}{text("bic")}</div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>{t("settings.sections.contact")}</CardTitle></CardHeader>
            <CardContent className="grid gap-4">
              {text("email", { type: "email" })}
              {text("phone", { type: "tel" })}
              {text("website")}
            </CardContent>
          </Card>
        </div>
        <Card>
          <CardHeader><CardTitle>{t("settings.sections.invoicing")}</CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            <Field id="c-term" label={t("settings.f.default_payment_term_days")} error={errs.default_payment_term_days}>
              <Input type="number" min={0} max={365} value={form.default_payment_term_days} disabled={!canEdit}
                     onChange={(e) => set("default_payment_term_days", Number(e.target.value))} />
            </Field>
            <Field id="c-invfmt" label={t("settings.f.invoice_number_format")} error={errs.invoice_number_format}
                   hint={t("settings.numberHint", { examples: inv.data?.examples.join(", ") ?? "…" })}>
              <Input value={form.invoice_number_format} disabled={!canEdit} onChange={(e) => set("invoice_number_format", e.target.value)} />
            </Field>
            <Field id="c-credfmt" label={t("settings.f.credit_number_format")} error={errs.credit_number_format}
                   hint={cred.data?.examples.join(", ")}>
              <Input value={form.credit_number_format} disabled={!canEdit} onChange={(e) => set("credit_number_format", e.target.value)} />
            </Field>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{t("settings.sections.kor")}</CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            <Checkbox id="c-kor" label={t("settings.f.kor_enabled")} checked={form.kor_enabled} disabled={!canEdit} onChange={(v) => set("kor_enabled", v)} />
            <p className="text-xs text-muted-foreground">{t("settings.korHint")}</p>
            <Field id="c-kortext" label={t("settings.f.kor_text")} error={errs.kor_text}>
              <Textarea rows={2} value={form.kor_text} disabled={!canEdit || !form.kor_enabled} onChange={(e) => set("kor_text", e.target.value)} />
            </Field>
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>{t("settings.sections.texts")}</CardTitle></CardHeader>
          <CardContent className="grid gap-4 lg:grid-cols-2">
            <Field id="c-footer" label={t("settings.f.invoice_footer")}>
              <Textarea rows={5} value={form.invoice_footer} disabled={!canEdit} onChange={(e) => set("invoice_footer", e.target.value)} />
            </Field>
            <Field id="c-terms" label={t("settings.f.terms_and_conditions")}>
              <Textarea rows={5} value={form.terms_and_conditions} disabled={!canEdit} onChange={(e) => set("terms_and_conditions", e.target.value)} />
            </Field>
          </CardContent>
        </Card>
        <Logo canEdit={canEdit} hasLogo={!!q.data?.has_logo} />
      </div>
      {canEdit && <div className="sticky bottom-0 -mx-4 flex justify-end border-t bg-background/95 px-4 py-3 backdrop-blur md:-mx-8 md:px-8"><Button type="submit" disabled={save.isPending}>{t("common.save")}</Button></div>}
    </form>
  );
}
