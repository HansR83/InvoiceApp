import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, FormError } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/textarea";
import { api, fieldErrors, type AccountType, type LedgerAccount } from "@/lib/api";

const TYPES: AccountType[] = ["asset", "liability", "equity", "revenue", "expense"];

function AccountForm({ account, onDone }: { account?: LedgerAccount; onDone: () => void }) {
  const { t } = useTranslation();
  const [f, setF] = useState({ code: account?.code ?? "", name: account?.name ?? "", account_type: account?.account_type ?? "expense" as AccountType,
    category: account?.category ?? "", rgs_code: account?.rgs_code ?? "", is_active: account?.is_active ?? true });
  const m = useMutation({
    mutationFn: () => account
      ? api(`/ledger-accounts/${account.id}`, { method: "PATCH", json: { name: f.name, category: f.category, rgs_code: f.rgs_code || null, is_active: f.is_active } })
      : api("/ledger-accounts", { method: "POST", json: { ...f, rgs_code: f.rgs_code || null } }),
    onSuccess: onDone,
  });
  const e = fieldErrors(m.error);
  return (
    <form className="grid gap-3" noValidate onSubmit={(ev) => { ev.preventDefault(); m.mutate(); }}>
      <FormError message={m.error && !Object.keys(e).length ? m.error.message : null} />
      <div className="grid grid-cols-[1fr_2fr] gap-3">
        <Field id="l-code" label={t("ledger.code")} error={e.code}><Input value={f.code} disabled={!!account} onChange={(x) => setF({ ...f, code: x.target.value })} /></Field>
        <Field id="l-name" label={t("ledger.name")} error={e.name}><Input value={f.name} onChange={(x) => setF({ ...f, name: x.target.value })} /></Field>
      </div>
      <Field id="l-type" label={t("ledger.type")}>
        <Select value={f.account_type} disabled={!!account} onChange={(x) => setF({ ...f, account_type: x.target.value as AccountType })}>
          {TYPES.map((ty) => <option key={ty} value={ty}>{t(`ledger.types.${ty}`)}</option>)}
        </Select>
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field id="l-cat" label={t("ledger.category")}><Input value={f.category} onChange={(x) => setF({ ...f, category: x.target.value })} /></Field>
        <Field id="l-rgs" label={t("ledger.rgs")}><Input value={f.rgs_code} onChange={(x) => setF({ ...f, rgs_code: x.target.value })} /></Field>
      </div>
      {account && !account.system_role && <Checkbox id="l-active" label={t("relations.f.is_active")} checked={f.is_active} onChange={(v) => setF({ ...f, is_active: v })} />}
      <Button type="submit" disabled={m.isPending}>{t("common.save")}</Button>
    </form>
  );
}

export function LedgerAccountsPage() {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const canEdit = hasRole("admin", "boekhouder");
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["ledger-accounts"], queryFn: () => api<LedgerAccount[]>("/ledger-accounts") });
  const [filter, setFilter] = useState("");
  const [editing, setEditing] = useState<LedgerAccount | "new" | null>(null);
  const done = () => { setEditing(null); qc.invalidateQueries({ queryKey: ["ledger-accounts"] }); };
  const rows = (q.data ?? []).filter((a) => !filter || `${a.code} ${a.name}`.toLowerCase().includes(filter.toLowerCase()));

  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">{t("ledger.hint")}</p>
      <div className="flex flex-wrap gap-2">
        <Input className="max-w-xs" aria-label={t("ledger.filter")} placeholder={t("ledger.filter")} value={filter} onChange={(e) => setFilter(e.target.value)} />
        {canEdit && <Button onClick={() => setEditing("new")}><Plus /> {t("ledger.newAccount")}</Button>}
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left"><tr>
            <th className="p-3 font-medium">{t("ledger.code")}</th><th className="p-3 font-medium">{t("ledger.name")}</th>
            <th className="hidden p-3 font-medium sm:table-cell">{t("ledger.type")}</th><th className="hidden p-3 font-medium md:table-cell">{t("ledger.category")}</th>
            <th className="hidden p-3 font-medium lg:table-cell">{t("ledger.rgs")}</th><th className="p-3"><span className="sr-only">{t("common.actions")}</span></th>
          </tr></thead>
          <tbody>
            {rows.map((a) => (
              <tr key={a.id} className={`border-t ${a.is_active ? "" : "opacity-60"}`}>
                <td className="p-3 font-mono">{a.code}</td>
                <td className="p-3">{a.name} {a.system_role && <Badge>{t("ledger.system")}</Badge>}</td>
                <td className="hidden p-3 sm:table-cell">{t(`ledger.types.${a.account_type}`)}</td>
                <td className="hidden p-3 md:table-cell">{a.category}</td>
                <td className="hidden p-3 font-mono text-xs lg:table-cell">{a.rgs_code}</td>
                <td className="p-3">{canEdit && <Button variant="ghost" size="sm" aria-label={`${t("common.edit")} ${a.code}`} onClick={() => setEditing(a)}><Pencil /></Button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent title={editing === "new" ? t("ledger.newAccount") : `${t("common.edit")} ${editing ? (editing as LedgerAccount).code : ""}`}>
          {editing && <AccountForm account={editing === "new" ? undefined : editing} onDone={done} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
