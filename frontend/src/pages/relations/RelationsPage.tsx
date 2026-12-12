import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Plus, Upload } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { useDebounced } from "@/hooks/useDebounced";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { FormError, FormSuccess } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/textarea";
import { api, download, type CustomerType, type ImportResult, type Page, type RelationListItem } from "@/lib/api";

function ImportDialog({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const run = useMutation({
    mutationFn: async (dry: boolean) => {
      const fd = new FormData();
      fd.append("file", file!);
      return api<ImportResult>(`/relations/import?dry_run=${dry}`, { method: "POST", body: fd });
    },
    onSuccess: (r) => { setResult(r); if (!r.dry_run) onDone(); },
  });
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">{t("relations.importHint")}</p>
      <input type="file" accept=".csv,text/csv" aria-label={t("relations.importTitle")}
             onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); }} className="text-sm" />
      <FormError message={run.error?.message} />
      {result && result.errors.length > 0 && (
        <div role="alert" className="max-h-60 overflow-y-auto rounded-md border border-destructive/40 bg-destructive/10 p-3 text-sm">
          <ul className="grid gap-1">{result.errors.map((e, i) => <li key={i}><strong>{t("relations.row", { row: e.row })}:</strong> {e.message}</li>)}</ul>
        </div>
      )}
      {result && !result.errors.length && (
        <FormSuccess message={result.dry_run ? t("relations.importChecked", { created: result.created, updated: result.updated }) : t("relations.importResult", { created: result.created, updated: result.updated })} />
      )}
      <div className="flex gap-2">
        <Button variant="outline" disabled={!file || run.isPending} onClick={() => run.mutate(true)}>{t("relations.check")}</Button>
        <Button disabled={!file || run.isPending || !result || result.errors.length > 0 || !result.dry_run} onClick={() => run.mutate(false)}>{t("relations.importNow")}</Button>
      </div>
    </div>
  );
}

export function RelationsPage() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { hasRole } = useAuth();
  const canWrite = hasRole("admin", "boekhouder", "medewerker");
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [ctype, setCtype] = useState("");
  const [tag, setTag] = useState("");
  const [inactive, setInactive] = useState(false);
  const [page, setPage] = useState(1);
  const [importing, setImporting] = useState(false);
  const dq = useDebounced(q);
  const params = new URLSearchParams({ page: String(page), page_size: "50" });
  if (dq) params.set("q", dq);
  if (role) params.set("role", role);
  if (ctype) params.set("customer_type", ctype);
  if (tag) params.set("tag", tag);
  if (!inactive) params.set("active", "true"); else params.set("active", "");
  const list = useQuery({ queryKey: ["relations", params.toString()], queryFn: () => api<Page<RelationListItem>>(`/relations?${params}`) });
  const tags = useQuery({ queryKey: ["relation-tags"], queryFn: () => api<string[]>("/relations/tags") });
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / list.data.page_size)) : 1;
  const exportParams = new URLSearchParams(params);
  exportParams.delete("page"); exportParams.delete("page_size");

  const roles = (r: RelationListItem) => (
    <span className="flex flex-wrap gap-1">
      {r.is_customer && <Badge>{t("relations.customer")}</Badge>}
      {r.is_supplier && <Badge>{t("relations.supplier")}</Badge>}
      {!r.is_active && <Badge tone="warning">{t("users.inactive")}</Badge>}
    </span>
  );

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("relations.title")}</h1>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => download(`/relations/export.csv?${exportParams}`, "relaties.csv")}><Download /> {t("relations.export")}</Button>
          {canWrite && <Button variant="outline" onClick={() => setImporting(true)}><Upload /> {t("relations.import")}</Button>}
          {canWrite && <Button onClick={() => nav("/relaties/nieuw")}><Plus /> {t("relations.new")}</Button>}
        </div>
      </div>
      <div className="grid gap-3 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <Input type="search" aria-label={t("common.search")} placeholder={t("relations.search")} value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select aria-label={t("relations.f.roles")} value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }}>
          <option value="">{t("relations.all")}</option>
          <option value="customer">{t("relations.customers")}</option>
          <option value="supplier">{t("relations.suppliers")}</option>
        </Select>
        <Select aria-label={t("relations.f.customer_type")} value={ctype} onChange={(e) => { setCtype(e.target.value); setPage(1); }}>
          <option value="">{t("relations.f.customer_type")}: {t("relations.all").toLowerCase()}</option>
          {(["nl", "eu_business", "non_eu", "private"] as CustomerType[]).map((c) => <option key={c} value={c}>{t(`relations.types.${c}`)}</option>)}
        </Select>
        <Select aria-label={t("relations.f.tags")} value={tag} onChange={(e) => { setTag(e.target.value); setPage(1); }}>
          <option value="">{t("relations.f.tags")}: {t("relations.all").toLowerCase()}</option>
          {tags.data?.map((tg) => <option key={tg} value={tg}>{tg}</option>)}
        </Select>
      </div>
      <Checkbox id="rel-inactive" label={t("relations.inactiveToo")} checked={inactive} onChange={(v) => { setInactive(v); setPage(1); }} />

      {list.data?.items.length === 0 && <p className="text-muted-foreground">{t("relations.none")}</p>}
      <div className="hidden overflow-x-auto rounded-lg border md:block">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left"><tr>
            <th className="p-3 font-medium">{t("relations.f.name")}</th><th className="p-3 font-medium">{t("relations.f.roles")}</th>
            <th className="p-3 font-medium">{t("relations.f.customer_type")}</th><th className="p-3 font-medium">{t("settings.f.city")}</th>
            <th className="p-3 font-medium">{t("relations.f.email")}</th><th className="p-3 font-medium">{t("relations.f.tags")}</th>
          </tr></thead>
          <tbody>
            {list.data?.items.map((r) => (
              <tr key={r.id} className="border-t hover:bg-muted/50">
                <td className="p-3"><Link className="font-medium text-primary hover:underline" to={`/relaties/${r.id}`}>{r.name}</Link>{r.code && <span className="ml-2 font-mono text-xs text-muted-foreground">{r.code}</span>}</td>
                <td className="p-3">{roles(r)}</td>
                <td className="p-3">{t(`relations.types.${r.customer_type}`)}</td>
                <td className="p-3">{r.city}{r.country !== "NL" && ` (${r.country})`}</td>
                <td className="p-3">{r.email}</td>
                <td className="p-3 text-xs text-muted-foreground">{r.tags.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="grid gap-3 md:hidden">
        {list.data?.items.map((r) => (
          <li key={r.id}>
            <Link to={`/relaties/${r.id}`} className="block rounded-lg border bg-card p-4">
              <div className="font-medium">{r.name}</div>
              <div className="text-sm text-muted-foreground">{[r.city, r.email].filter(Boolean).join(" · ")}</div>
              <div className="mt-2">{roles(r)}</div>
            </Link>
          </li>
        ))}
      </ul>
      {pages > 1 && (
        <div className="flex items-center justify-between">
          <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t("common.previous")}</Button>
          <span className="text-sm text-muted-foreground">{t("common.page", { page, pages })}</span>
          <Button variant="outline" disabled={page >= pages} onClick={() => setPage(page + 1)}>{t("common.next")}</Button>
        </div>
      )}
      <Dialog open={importing} onOpenChange={setImporting}>
        <DialogContent title={t("relations.importTitle")}>
          <ImportDialog onDone={() => { qc.invalidateQueries({ queryKey: ["relations"] }); qc.invalidateQueries({ queryKey: ["relation-tags"] }); }} />
        </DialogContent>
      </Dialog>
    </div>
  );
}
