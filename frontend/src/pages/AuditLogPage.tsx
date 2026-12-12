import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { api, type AuditEntry, type Page } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

const ACTIONS = ["create", "update", "delete", "finalize", "deactivate", "view", "export", "anonymize", "vies_check", "login", "logout", "login_failed",
  "password_change", "password_reset", "password_reset_by_admin", "totp_enable", "totp_disable", "unlock"];

function Changes({ e }: { e: AuditEntry }) {
  const { t } = useTranslation();
  const keys = Array.from(new Set([...Object.keys(e.old_value ?? {}), ...Object.keys(e.new_value ?? {})]));
  if (!keys.length) return <span className="text-muted-foreground">{e.note ?? t("common.none")}</span>;
  const show = (v: unknown) => (v === null || v === undefined ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v));
  return (
    <details>
      <summary className="cursor-pointer text-primary">{keys.length} veld(en)</summary>
      <dl className="mt-2 grid gap-1 text-xs">
        {keys.map((k) => (
          <div key={k} className="grid grid-cols-[8rem_1fr] gap-2">
            <dt className="font-mono text-muted-foreground">{k}</dt>
            <dd>
              {e.old_value && k in e.old_value && <span className="line-through opacity-70">{show(e.old_value[k])}</span>}{" "}
              {e.new_value && k in e.new_value && <span>{show(e.new_value[k])}</span>}
            </dd>
          </div>
        ))}
      </dl>
      {e.note && <p className="mt-1 text-xs text-muted-foreground">{e.note}</p>}
    </details>
  );
}

export function AuditLogPage() {
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const [entity, setEntity] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const params = new URLSearchParams({ page: String(page), page_size: "50" });
  if (action) params.set("action", action);
  if (entity) params.set("entity_type", entity);
  if (from) params.set("date_from", from);
  if (to) params.set("date_to", to);
  const q = useQuery({ queryKey: ["audit", params.toString()], queryFn: () => api<Page<AuditEntry>>(`/audit-log?${params}`) });
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / q.data.page_size)) : 1;
  const actionLabel = (a: string) => t(`audit.actions.${a}`, { defaultValue: a });

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("audit.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("audit.hint")}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-4">
        <Field id="f-action" label={t("audit.filterAction")}>
          <Select value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }}>
            <option value="">{t("audit.all")}</option>
            {ACTIONS.map((a) => <option key={a} value={a}>{actionLabel(a)}</option>)}
          </Select>
        </Field>
        <Field id="f-entity" label={t("audit.filterEntity")}>
          <Input value={entity} placeholder="user" onChange={(e) => { setEntity(e.target.value); setPage(1); }} />
        </Field>
        <Field id="f-from" label={t("audit.from")}><Input type="date" value={from} onChange={(e) => { setFrom(e.target.value); setPage(1); }} /></Field>
        <Field id="f-to" label={t("audit.to")}><Input type="date" value={to} onChange={(e) => { setTo(e.target.value); setPage(1); }} /></Field>
      </div>

      <div className="hidden overflow-x-auto rounded-lg border md:block">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left">
            <tr>
              <th className="p-3 font-medium">{t("audit.when")}</th>
              <th className="p-3 font-medium">{t("audit.user")}</th>
              <th className="p-3 font-medium">{t("audit.action")}</th>
              <th className="p-3 font-medium">{t("audit.entity")}</th>
              <th className="p-3 font-medium">{t("audit.details")}</th>
            </tr>
          </thead>
          <tbody>
            {q.data?.items.map((e) => (
              <tr key={e.id} className="border-t align-top">
                <td className="whitespace-nowrap p-3">{formatDateTime(e.occurred_at)}</td>
                <td className="p-3">{e.user_email ?? t("audit.system")}</td>
                <td className="p-3">{actionLabel(e.action)}</td>
                <td className="p-3 font-mono text-xs">{e.entity_type}{e.entity_id ? ` #${e.entity_id}` : ""}</td>
                <td className="p-3"><Changes e={e} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="grid gap-3 md:hidden">
        {q.data?.items.map((e) => (
          <li key={e.id} className="rounded-lg border bg-card p-4 text-sm">
            <div className="font-medium">{actionLabel(e.action)} · <span className="font-mono text-xs">{e.entity_type}{e.entity_id ? ` #${e.entity_id}` : ""}</span></div>
            <div className="text-muted-foreground">{formatDateTime(e.occurred_at)} · {e.user_email ?? t("audit.system")}</div>
            <div className="mt-2"><Changes e={e} /></div>
          </li>
        ))}
      </ul>

      <div className="flex items-center justify-between">
        <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t("common.previous")}</Button>
        <span className="text-sm text-muted-foreground">{t("common.page", { page, pages })}</span>
        <Button variant="outline" disabled={page >= pages} onClick={() => setPage(page + 1)}>{t("common.next")}</Button>
      </div>
    </div>
  );
}
