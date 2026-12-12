import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, Undo2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { Autocomplete } from "@/components/ui/autocomplete";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DateInput } from "@/components/ui/date-input";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, FormError, FormSuccess } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useDebounced } from "@/hooks/useDebounced";
import { api, fieldErrors, type JournalCode, type JournalEntry, type LedgerAccount, type Page, type RelationListItem } from "@/lib/api";
import { centsToDecimal, toCents } from "@/lib/cents";
import { formatDate, formatMoney } from "@/lib/format";
import { toDecimal } from "@/pages/items/ItemsPage";

const JOURNALS: JournalCode[] = ["sales", "purchase", "bank", "cash", "memorial", "opening", "closing"];
const today = () => new Date().toISOString().slice(0, 10);

function EntryLines({ e }: { e: JournalEntry }) {
  const { t } = useTranslation();
  return (
    <table className="w-full text-sm">
      <thead className="text-left text-muted-foreground"><tr>
        <th className="py-1 font-medium">{t("journal.account")}</th><th className="py-1 font-medium">{t("journal.description")}</th>
        <th className="py-1 text-right font-medium">{t("journal.debit")}</th><th className="py-1 text-right font-medium">{t("journal.credit")}</th>
      </tr></thead>
      <tbody>
        {e.lines.map((l) => (
          <tr key={l.id} className="border-t">
            <td className="py-1 pr-2">{l.account_code} {l.account_name}</td>
            <td className="py-1 pr-2 text-muted-foreground">{l.description}{l.vat_code && ` (${l.vat_code})`}</td>
            <td className="whitespace-nowrap py-1 text-right tabular-nums">{Number(l.debit) ? formatMoney(l.debit) : ""}</td>
            <td className="whitespace-nowrap py-1 text-right tabular-nums">{Number(l.credit) ? formatMoney(l.credit) : ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

interface MemLine { key: number; account_id: number | null; description: string; debit: string; credit: string; relation: RelationListItem | null; relText: string }
let k = 1;
const memLine = (): MemLine => ({ key: k++, account_id: null, description: "", debit: "", credit: "", relation: null, relText: "" });

function MemorialForm({ onDone }: { onDone: (e: JournalEntry) => void }) {
  const { t } = useTranslation();
  const accounts = useQuery({ queryKey: ["ledger-accounts"], queryFn: () => api<LedgerAccount[]>("/ledger-accounts") });
  const [date, setDate] = useState<string | null>(today());
  const [desc, setDesc] = useState("");
  const [lines, setLines] = useState<MemLine[]>([memLine(), memLine()]);
  const upd = (key: number, p: Partial<MemLine>) => setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...p } : l)));
  const cents = (s: string) => (s.trim() ? toCents(toDecimal(s)) ?? 0 : 0);
  const debit = lines.reduce((s, l) => s + cents(l.debit), 0), credit = lines.reduce((s, l) => s + cents(l.credit), 0);
  const save = useMutation({
    mutationFn: () => api<JournalEntry>("/journal-entries", { method: "POST", json: {
      entry_date: date, description: desc,
      lines: lines.filter((l) => l.account_id || l.debit || l.credit).map((l) => ({
        account_id: l.account_id ?? 0, description: l.description, debit: l.debit.trim() ? toDecimal(l.debit) : "0",
        credit: l.credit.trim() ? toDecimal(l.credit) : "0", relation_id: l.relation?.id ?? null })),
    } }),
    onSuccess: onDone,
  });
  const errs = fieldErrors(save.error);
  const needsRel = (id: number | null) => ["debtors", "creditors"].includes(accounts.data?.find((a) => a.id === id)?.system_role ?? "");
  return (
    <form className="grid gap-4" noValidate onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <p className="text-sm text-muted-foreground">{t("journal.memorialHint")}</p>
      <FormError message={save.error ? (Object.keys(errs).length ? Object.values(errs).join(" ") : save.error.message) : null} />
      <div className="grid gap-4 sm:grid-cols-[10rem_1fr]">
        <Field id="mem-date" label={t("journal.date")} error={errs.entry_date}><DateInput value={date} onChange={setDate} /></Field>
        <Field id="mem-desc" label={t("journal.description")} error={errs.description}><Input value={desc} onChange={(e) => setDesc(e.target.value)} /></Field>
      </div>
      {lines.map((l, i) => (
        <fieldset key={l.key} className="grid grid-cols-2 gap-2 rounded-md border p-3 sm:grid-cols-[2fr_1fr_1fr_auto]" aria-label={`Regel ${i + 1}`}>
          <div className="col-span-2 grid gap-1 sm:col-span-1"><Label htmlFor={`m-acc-${l.key}`}>{t("journal.account")}</Label>
            <Select id={`m-acc-${l.key}`} value={l.account_id ?? ""} onChange={(e) => upd(l.key, { account_id: e.target.value ? Number(e.target.value) : null })}>
              <option value="" />
              {accounts.data?.filter((a) => a.is_active).map((a) => <option key={a.id} value={a.id}>{a.code} {a.name}</option>)}
            </Select></div>
          <div className="grid gap-1"><Label htmlFor={`m-d-${l.key}`}>{t("journal.debit")}</Label>
            <Input id={`m-d-${l.key}`} inputMode="decimal" className="text-right" value={l.debit} onChange={(e) => upd(l.key, { debit: e.target.value, ...(e.target.value ? { credit: "" } : {}) })} /></div>
          <div className="grid gap-1"><Label htmlFor={`m-c-${l.key}`}>{t("journal.credit")}</Label>
            <Input id={`m-c-${l.key}`} inputMode="decimal" className="text-right" value={l.credit} onChange={(e) => upd(l.key, { credit: e.target.value, ...(e.target.value ? { debit: "" } : {}) })} /></div>
          <div className="flex items-end"><Button type="button" variant="ghost" size="icon" aria-label={`Regel ${i + 1} verwijderen`} disabled={lines.length <= 2}
            onClick={() => setLines(lines.filter((x) => x.key !== l.key))}><Trash2 /></Button></div>
          <div className="col-span-2 grid gap-1 sm:col-span-4"><Label htmlFor={`m-ds-${l.key}`}>{t("journal.description")}</Label>
            <Input id={`m-ds-${l.key}`} value={l.description} onChange={(e) => upd(l.key, { description: e.target.value })} /></div>
          {needsRel(l.account_id) && (
            <div className="col-span-2 grid gap-1 sm:col-span-4"><Label htmlFor={`m-rel-${l.key}`}>{t("journal.relationNeeded")}</Label>
              <Autocomplete<RelationListItem> id={`m-rel-${l.key}`} value={l.relText}
                onTextChange={(v) => upd(l.key, { relText: v, ...(l.relation && v !== l.relation.name ? { relation: null } : {}) })}
                queryKey="rel-search" fetcher={async (q) => (await api<Page<RelationListItem>>(`/relations?q=${encodeURIComponent(q)}&page_size=10`)).items}
                itemKey={(r) => r.id} onSelect={(r) => upd(l.key, { relation: r, relText: r.name })} render={(r) => r.name} /></div>
          )}
        </fieldset>
      ))}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button type="button" variant="outline" onClick={() => setLines([...lines, memLine()])}><Plus /> {t("journal.addLine")}</Button>
        <span className={debit === credit && debit > 0 ? "text-sm text-success" : "text-sm text-destructive"} aria-live="polite">
          {t("journal.debit")} {formatMoney(centsToDecimal(debit))} · {t("journal.credit")} {formatMoney(centsToDecimal(credit))} ·{" "}
          {debit === credit ? t("journal.balanced") : `${t("journal.difference")} ${formatMoney(centsToDecimal(debit - credit))}`}
        </span>
      </div>
      <div className="flex justify-end"><Button type="submit" disabled={save.isPending || debit !== credit || debit === 0}>{t("journal.save")}</Button></div>
    </form>
  );
}

function ReverseForm({ entry, onDone }: { entry: JournalEntry; onDone: (e: JournalEntry) => void }) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  const save = useMutation({ mutationFn: () => api<JournalEntry>(`/journal-entries/${entry.id}/reverse`, { method: "POST", json: { reason } }), onSuccess: onDone });
  const errs = fieldErrors(save.error);
  return (
    <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <p className="text-sm text-muted-foreground">{t("journal.reverseHint")}</p>
      <FormError message={save.error && !errs.reason ? save.error.message : null} />
      <Field id="rev-reason" label={t("journal.reason")} error={errs.reason}><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      <div className="flex justify-end"><Button type="submit" disabled={save.isPending}><Undo2 /> {t("journal.reverse")}</Button></div>
    </form>
  );
}

export function JournalPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const { hasRole } = useAuth();
  const canFinance = hasRole("admin", "boekhouder");
  const [sp, setSp] = useSearchParams();
  const openId = sp.get("post") ? Number(sp.get("post")) : null;
  const [journal, setJournal] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [memorial, setMemorial] = useState(false);
  const [reverse, setReverse] = useState<JournalEntry | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const dq = useDebounced(q);
  const params = new URLSearchParams({ page: String(page), page_size: "50" });
  if (journal) params.set("journal", journal);
  if (dq) params.set("q", dq);
  const list = useQuery({ queryKey: ["journal", params.toString()], queryFn: () => api<Page<JournalEntry>>(`/journal-entries?${params}`) });
  const single = useQuery({ queryKey: ["journal-entry", openId], queryFn: () => api<JournalEntry>(`/journal-entries/${openId}`), enabled: !!openId });
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / list.data.page_size)) : 1;
  const toggle = (id: number) => setExpanded((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["journal"] }); qc.invalidateQueries({ queryKey: ["journal-entry"] }); };

  const row = (e: JournalEntry, open: boolean) => (
    <li key={e.id} className="rounded-lg border bg-card">
      <button type="button" className="grid w-full gap-1 p-3 text-left text-sm md:grid-cols-[7rem_9rem_6rem_1fr_8rem] md:items-center" aria-expanded={open} onClick={() => toggle(e.id)}>
        <span className="tabular-nums">{formatDate(e.entry_date)}</span>
        <span className="font-medium">{e.number}</span>
        <span><Badge>{t(`journal.journals.${e.journal}`)}</Badge></span>
        <span>{e.description}{e.relation_name && <span className="text-muted-foreground"> · {e.relation_name}</span>}
          {e.reversed_by_id && <span className="ml-2"><Badge tone="warning">{t("journal.reversedBy")}</Badge></span>}
          {e.reverses_entry_id && <span className="ml-2"><Badge>{t("journal.reverses")} #{e.reverses_entry_id}</Badge></span>}</span>
        <span className="text-right tabular-nums">{formatMoney(e.total)}</span>
      </button>
      {open && (
        <div className="grid gap-3 border-t p-3">
          <EntryLines e={e} />
          <div className="flex flex-wrap gap-2">
            {e.source_link && <Button asChild variant="outline" size="sm"><Link to={e.source_link}>{t("journal.source")}</Link></Button>}
            {canFinance && e.journal === "memorial" && !e.reversed_by_id && !e.reverses_entry_id &&
              <Button variant="outline" size="sm" onClick={() => setReverse(e)}><Undo2 /> {t("journal.reverse")}</Button>}
          </div>
        </div>
      )}
    </li>
  );

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("journal.title")}</h1>
        {canFinance && <Button onClick={() => setMemorial(true)}><Plus /> {t("journal.newMemorial")}</Button>}
      </div>
      <p className="text-sm text-muted-foreground">{t("journal.hint")}</p>
      <FormSuccess message={notice} />
      {single.data && (
        <section aria-label={single.data.number} className="grid gap-2">
          <ul>{row(single.data, true)}</ul>
          <button type="button" className="justify-self-start text-sm text-primary hover:underline" onClick={() => setSp({})}>{t("common.close")}</button>
        </section>
      )}
      <div className="grid gap-3 md:grid-cols-[2fr_1fr]">
        <Input type="search" aria-label={t("common.search")} placeholder={`${t("journal.number")} / ${t("journal.description")}`} value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <Select aria-label={t("journal.journal")} value={journal} onChange={(e) => { setJournal(e.target.value); setPage(1); }}>
          <option value="">{t("journal.all")}</option>
          {JOURNALS.map((j) => <option key={j} value={j}>{t(`journal.journals.${j}`)}</option>)}
        </Select>
      </div>
      {list.data?.items.length === 0 && <p className="text-muted-foreground">{t("journal.none")}</p>}
      <ul className="grid gap-2">{list.data?.items.map((e) => row(e, expanded.has(e.id)))}</ul>
      {pages > 1 && (
        <div className="flex items-center justify-between">
          <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t("common.previous")}</Button>
          <span className="text-sm text-muted-foreground">{t("common.page", { page, pages })}</span>
          <Button variant="outline" disabled={page >= pages} onClick={() => setPage(page + 1)}>{t("common.next")}</Button>
        </div>
      )}
      <Dialog open={memorial} onOpenChange={setMemorial}>
        <DialogContent title={t("journal.newMemorial")} className="max-w-3xl">
          <MemorialForm onDone={(e) => { setMemorial(false); refresh(); setNotice(t("journal.saved", { number: e.number })); setExpanded(new Set([e.id])); }} />
        </DialogContent>
      </Dialog>
      <Dialog open={!!reverse} onOpenChange={(o) => !o && setReverse(null)}>
        <DialogContent title={`${t("journal.reverse")} ${reverse?.number ?? ""}`}>
          {reverse && <ReverseForm entry={reverse} onDone={(e) => { setReverse(null); refresh(); setNotice(t("journal.saved", { number: e.number })); }} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
