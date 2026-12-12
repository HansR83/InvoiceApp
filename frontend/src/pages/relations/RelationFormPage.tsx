import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FormError } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Checkbox, Textarea } from "@/components/ui/textarea";
import { api, fieldErrors, type Address, type Contact, type CustomerType, type InvoiceLanguage, type Relation } from "@/lib/api";

/** Default invoice language for a country; the user can always choose another. */
const languageFor = (country: string): InvoiceLanguage =>
  ["NL", "BE", "SR"].includes(country) ? "nl" : ["DE", "AT", "CH", "LI"].includes(country) ? "de" : "en";

interface Form {
  code: string; name: string; is_company: boolean; is_customer: boolean; is_supplier: boolean; customer_type: CustomerType;
  email: string; invoice_email: string; phone: string; website: string; kvk_number: string; vat_number: string; country: string; language: InvoiceLanguage;
  payment_term_days: string; iban: string; bic: string; notes: string; tags: string; is_active: boolean;
  addresses: Address[]; contacts: Contact[];
}

const EMPTY: Form = {
  code: "", name: "", is_company: true, is_customer: true, is_supplier: false, customer_type: "nl", email: "", invoice_email: "",
  phone: "", website: "", kvk_number: "", vat_number: "", country: "NL", language: "nl", payment_term_days: "", iban: "", bic: "", notes: "",
  tags: "", is_active: true, addresses: [{ kind: "billing", street: "", postal_code: "", city: "", country: "NL" }], contacts: [],
};

function fromRelation(r: Relation): Form {
  const addresses = r.addresses.length ? r.addresses : EMPTY.addresses;
  return { ...r, code: r.code ?? "", payment_term_days: r.payment_term_days?.toString() ?? "", tags: r.tags.join(", "), addresses, contacts: r.contacts };
}

export function RelationFormPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const existing = useQuery({ queryKey: ["relation", id], queryFn: () => api<Relation>(`/relations/${id}`), enabled: !!id });
  const [f, setF] = useState<Form | null>(id ? null : EMPTY);
  useEffect(() => { if (existing.data && !f) setF(fromRelation(existing.data)); }, [existing.data, f]);

  const save = useMutation({
    mutationFn: (form: Form) => {
      const body = {
        ...form, code: form.code || null, email: form.email || null, invoice_email: form.invoice_email || null,
        payment_term_days: form.payment_term_days === "" ? null : Number(form.payment_term_days),
        tags: form.tags.split(",").map((x) => x.trim()).filter(Boolean),
        addresses: form.addresses.map(({ id: _id, ...a }) => ({ ...a, country: a.country || form.country })),
        contacts: form.contacts.map(({ id: _id, ...c }) => c),
      };
      return id ? api<Relation>(`/relations/${id}`, { method: "PUT", json: body }) : api<Relation>("/relations", { method: "POST", json: body });
    },
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["relations"] }); qc.setQueryData(["relation", String(r.id)], r); nav(`/relaties/${r.id}`); },
  });
  if (!f) return <p className="text-muted-foreground">{t("common.loading")}</p>;
  const e = fieldErrors(save.error);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => {
    if (k === "country") {
      // Addresses that still have the old country follow the relation's country.
      const country = String(v).toUpperCase();
      // The invoice language follows the country too, unless it was chosen by hand.
      const language = f.language === languageFor(f.country) ? languageFor(country) : f.language;
      setF({ ...f, country, language, addresses: f.addresses.map((a) => (a.country === f.country ? { ...a, country } : a)) });
    } else setF({ ...f, [k]: v });
  };
  const text = (k: keyof Form, props: React.InputHTMLAttributes<HTMLInputElement> = {}, hint?: string) => (
    <Field id={`r-${k}`} label={t(`relations.f.${k}`)} error={e[k]} hint={hint}>
      <Input value={String(f[k] ?? "")} onChange={(x) => set(k, x.target.value as never)} {...props} />
    </Field>
  );
  const setAddr = (i: number, patch: Partial<Address>) => set("addresses", f.addresses.map((a, j) => (j === i ? { ...a, ...patch } : a)));
  const setContact = (i: number, patch: Partial<Contact>) => set("contacts", f.contacts.map((c, j) => (j === i ? { ...c, ...patch } : c)));
  const generalError = e[""] ?? (save.error ? (Object.keys(e).length ? t("common.checkFields") : save.error.message) : null);

  return (
    <form className="grid gap-6" noValidate onSubmit={(ev) => { ev.preventDefault(); save.mutate(f); }}>
      <h1 className="text-2xl font-semibold">{id ? t("relations.edit") : t("relations.new")}</h1>
      <FormError message={generalError} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>{t("settings.sections.company")}</CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            {text("name", { required: true, autoFocus: true })}
            <div className="grid grid-cols-2 gap-3">
              {text("code")}
              <Field id="r-is_company" label={t("relations.f.is_company")}>
                <Select value={f.is_company ? "1" : "0"} onChange={(x) => set("is_company", x.target.value === "1")}>
                  <option value="1">{t("relations.company")}</option><option value="0">{t("relations.person")}</option>
                </Select>
              </Field>
            </div>
            <fieldset className="grid gap-2">
              <legend className="mb-1 text-sm font-medium">{t("relations.f.roles")}</legend>
              <div className="flex gap-4">
                <Checkbox id="r-cust" label={t("relations.customer")} checked={f.is_customer} onChange={(v) => set("is_customer", v)} />
                <Checkbox id="r-supp" label={t("relations.supplier")} checked={f.is_supplier} onChange={(v) => set("is_supplier", v)} />
              </div>
            </fieldset>
            <div className="grid grid-cols-[2fr_1fr] gap-3">
              <Field id="r-ctype" label={t("relations.f.customer_type")} error={e.customer_type}>
                <Select value={f.customer_type} onChange={(x) => set("customer_type", x.target.value as CustomerType)}>
                  {(["nl", "eu_business", "non_eu", "private"] as CustomerType[]).map((c) => <option key={c} value={c}>{t(`relations.types.${c}`)}</option>)}
                </Select>
              </Field>
              {text("country", { maxLength: 2 })}
            </div>
            <Field id="r-language" label={t("relations.f.language")} error={e.language} hint={t("relations.languageHint")}>
              <Select value={f.language} onChange={(x) => set("language", x.target.value as InvoiceLanguage)}>
                {(["nl", "en", "de"] as InvoiceLanguage[]).map((l) => <option key={l} value={l}>{t(`relations.languages.${l}`)}</option>)}
              </Select>
            </Field>
            {text("tags", {}, t("relations.tagsHint"))}
            <Checkbox id="r-active" label={t("relations.f.is_active")} checked={f.is_active} onChange={(v) => set("is_active", v)} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{t("settings.sections.contact")}</CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            {text("email", { type: "email" })}
            {text("invoice_email", { type: "email" })}
            <div className="grid grid-cols-2 gap-3">{text("phone", { type: "tel" })}{text("website")}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{t("settings.sections.finance")}</CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            <div className="grid grid-cols-2 gap-3">{text("kvk_number", { inputMode: "numeric", maxLength: 8 })}{text("vat_number")}</div>
            <div className="grid grid-cols-[2fr_1fr] gap-3">{text("iban")}{text("bic")}</div>
            {text("payment_term_days", { type: "number", min: 0, max: 365 }, t("relations.termHint"))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{t("relations.addresses")}</CardTitle></CardHeader>
          <CardContent className="grid gap-5">
            {f.addresses.map((a, i) => (
              <fieldset key={i} className="grid gap-3">
                <legend className="mb-1 flex w-full items-center justify-between text-sm font-medium">
                  {t(`relations.${a.kind}`)}
                  {i > 0 && <Button type="button" variant="ghost" size="sm" onClick={() => set("addresses", f.addresses.filter((_, j) => j !== i))}><Trash2 /> {t("relations.remove")}</Button>}
                </legend>
                <Field id={`a-${i}-street`} label={t("settings.f.street")}><Input value={a.street} onChange={(x) => setAddr(i, { street: x.target.value })} /></Field>
                <div className="grid grid-cols-[1fr_2fr_auto] gap-3">
                  <Field id={`a-${i}-pc`} label={t("settings.f.postal_code")} error={e[`addresses.${i}`]}><Input value={a.postal_code} onChange={(x) => setAddr(i, { postal_code: x.target.value })} /></Field>
                  <Field id={`a-${i}-city`} label={t("settings.f.city")}><Input value={a.city} onChange={(x) => setAddr(i, { city: x.target.value })} /></Field>
                  <Field id={`a-${i}-country`} label={t("settings.f.country")}><Input className="w-16" maxLength={2} value={a.country} onChange={(x) => setAddr(i, { country: x.target.value.toUpperCase() })} /></Field>
                </div>
              </fieldset>
            ))}
            {!f.addresses.some((a) => a.kind === "delivery") && (
              <Button type="button" variant="outline" className="w-fit" onClick={() => set("addresses", [...f.addresses, { kind: "delivery", street: "", postal_code: "", city: "", country: f.country }])}>
                <Plus /> {t("relations.addDelivery")}
              </Button>
            )}
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>{t("relations.contacts")}</CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            {f.contacts.map((c, i) => (
              <div key={i} className="grid items-end gap-3 sm:grid-cols-[2fr_1fr_2fr_1fr_auto]">
                <Field id={`c-${i}-name`} label={t("relations.contactName")} error={e[`contacts.${i}.name`]}><Input value={c.name} onChange={(x) => setContact(i, { name: x.target.value })} /></Field>
                <Field id={`c-${i}-fn`} label={t("relations.contactFunction")}><Input value={c.function} onChange={(x) => setContact(i, { function: x.target.value })} /></Field>
                <Field id={`c-${i}-email`} label={t("relations.f.email")} error={e[`contacts.${i}.email`]}><Input type="email" value={c.email} onChange={(x) => setContact(i, { email: x.target.value })} /></Field>
                <Field id={`c-${i}-phone`} label={t("relations.f.phone")}><Input value={c.phone} onChange={(x) => setContact(i, { phone: x.target.value })} /></Field>
                <Button type="button" variant="ghost" size="icon" aria-label={t("relations.remove")} onClick={() => set("contacts", f.contacts.filter((_, j) => j !== i))}><Trash2 /></Button>
              </div>
            ))}
            <Button type="button" variant="outline" className="w-fit" onClick={() => set("contacts", [...f.contacts, { name: "", function: "", email: "", phone: "" }])}><Plus /> {t("relations.addContact")}</Button>
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardContent className="pt-5">
            <Field id="r-notes" label={t("relations.f.notes")}><Textarea rows={4} value={f.notes} onChange={(x) => set("notes", x.target.value)} /></Field>
          </CardContent>
        </Card>
      </div>
      <div className="sticky bottom-0 -mx-4 flex justify-end gap-2 border-t bg-background/95 px-4 py-3 backdrop-blur md:-mx-8 md:px-8">
        <Button type="button" variant="outline" onClick={() => nav(-1)}>{t("common.cancel")}</Button>
        <Button type="submit" disabled={save.isPending}>{t("common.save")}</Button>
      </div>
    </form>
  );
}
