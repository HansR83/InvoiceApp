import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Pencil, Plus, Unlock, UserX, UserCheck } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/auth/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog, DialogContent } from "@/components/ui/dialog";
import { Field, FormError } from "@/components/ui/form";
import { Input, Select } from "@/components/ui/input";
import { api, ApiError, type Role, type User } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { emailError, passwordError } from "@/lib/validation";

const ROLES: Role[] = ["admin", "boekhouder", "medewerker", "alleen_lezen"];

function isLocked(u: User) {
  return !!u.locked_until && new Date(u.locked_until) > new Date();
}

function StatusBadges({ u }: { u: User }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap gap-1">
      {u.is_active ? <Badge tone="success">{t("users.active")}</Badge> : <Badge>{t("users.inactive")}</Badge>}
      {isLocked(u) && <Badge tone="destructive">{t("users.locked")}</Badge>}
      {u.totp_enabled && <Badge>{t("users.twofa")}</Badge>}
    </div>
  );
}

function UserForm({ user, onDone }: { user?: User; onDone: () => void }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [email, setEmail] = useState(user?.email ?? "");
  const [name, setName] = useState(user?.full_name ?? "");
  const [role, setRole] = useState<Role>(user?.role ?? "medewerker");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Record<string, string | undefined>>({});
  const m = useMutation({
    mutationFn: () =>
      user
        ? api<User>(`/users/${user.id}`, { method: "PATCH", json: { email, full_name: name, role } })
        : api<User>("/users", { method: "POST", json: { email, full_name: name, role, password } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["users"] }); onDone(); },
  });

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const fe = { email: emailError(email), password: user ? undefined : passwordError(password) };
    setErrors(fe);
    if (!fe.email && !fe.password) m.mutate();
  }

  const apiErr = m.error instanceof ApiError ? m.error : null;
  return (
    <form onSubmit={submit} className="grid gap-4" noValidate>
      <FormError message={apiErr?.message ?? (m.error ? t("common.error") : null)} />
      <Field id="u-name" label={t("users.name")}><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
      <Field id="u-email" label={t("users.email")} error={errors.email ?? apiErr?.fieldError("email")}>
        <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Field id="u-role" label={t("users.role")}>
        <Select value={role} onChange={(e) => setRole(e.target.value as Role)}>
          {ROLES.map((r) => <option key={r} value={r}>{t(`roles.${r}`)}</option>)}
        </Select>
      </Field>
      {!user && (
        <Field id="u-pw" label={t("users.tempPassword")} hint={`${t("users.tempHint")} ${t("password.rules")}`} error={errors.password}>
          <Input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
      )}
      <Button type="submit" disabled={m.isPending}>{t("common.save")}</Button>
    </form>
  );
}

function ResetForm({ user, onDone }: { user: User; onDone: () => void }) {
  const { t } = useTranslation();
  const [pw, setPw] = useState("");
  const [totp, setTotp] = useState(false);
  const [err, setErr] = useState<string | undefined>();
  const m = useMutation({
    mutationFn: () => api(`/users/${user.id}/reset`, { method: "POST", json: { new_password: pw, reset_totp: totp } }),
    onSuccess: onDone,
  });
  return (
    <form className="grid gap-4" noValidate onSubmit={(e) => { e.preventDefault(); const pe = passwordError(pw); setErr(pe); if (!pe) m.mutate(); }}>
      <FormError message={m.error?.message} />
      <Field id="r-pw" label={t("users.tempPassword")} hint={t("users.tempHint")} error={err}>
        <Input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} />
      </Field>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" className="h-4 w-4" checked={totp} onChange={(e) => setTotp(e.target.checked)} />
        {t("users.resetTotp")}
      </label>
      <Button type="submit" disabled={m.isPending}>{t("users.reset")}</Button>
    </form>
  );
}

export function UsersPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const { user: me } = useAuth();
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/users") });
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<User | null>(null);
  const [resetting, setResetting] = useState<User | null>(null);
  const [deactivating, setDeactivating] = useState<User | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Partial<User> }) => api(`/users/${id}`, { method: "PATCH", json: body }),
    onSuccess: () => { setDeactivating(null); qc.invalidateQueries({ queryKey: ["users"] }); },
    onError: (e) => { setDeactivating(null); setActionError(e.message); },
  });
  const unlock = useMutation({
    mutationFn: (id: number) => api(`/users/${id}/unlock`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });

  const actions = (u: User) => (
    <div className="flex flex-wrap gap-1">
      <Button variant="ghost" size="sm" onClick={() => setEditing(u)} aria-label={`${t("common.edit")} ${u.email}`}><Pencil /></Button>
      <Button variant="ghost" size="sm" onClick={() => setResetting(u)} aria-label={`${t("users.reset")} ${u.email}`}><KeyRound /></Button>
      {isLocked(u) && <Button variant="ghost" size="sm" onClick={() => unlock.mutate(u.id)} aria-label={`${t("users.unlock")} ${u.email}`}><Unlock /></Button>}
      {u.id !== me?.id && (u.is_active
        ? <Button variant="ghost" size="sm" onClick={() => setDeactivating(u)} aria-label={`${t("users.deactivate")} ${u.email}`}><UserX /></Button>
        : <Button variant="ghost" size="sm" onClick={() => patch.mutate({ id: u.id, body: { is_active: true } })} aria-label={`${t("users.activate")} ${u.email}`}><UserCheck /></Button>)}
    </div>
  );

  return (
    <div className="grid gap-6">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("users.title")}</h1>
        <Button onClick={() => setCreating(true)}><Plus /> {t("users.new")}</Button>
      </div>
      {actionError && <FormError message={actionError} />}
      {users.isLoading && <p className="text-muted-foreground">{t("common.loading")}</p>}

      {/* Desktop table */}
      <div className="hidden overflow-x-auto rounded-lg border md:block">
        <table className="w-full text-sm">
          <thead className="bg-muted text-left">
            <tr>
              <th className="p-3 font-medium">{t("users.name")}</th>
              <th className="p-3 font-medium">{t("users.email")}</th>
              <th className="p-3 font-medium">{t("users.role")}</th>
              <th className="p-3 font-medium">{t("users.status")}</th>
              <th className="p-3 font-medium">{t("users.lastLogin")}</th>
              <th className="p-3 font-medium"><span className="sr-only">{t("common.actions")}</span></th>
            </tr>
          </thead>
          <tbody>
            {users.data?.map((u) => (
              <tr key={u.id} className="border-t">
                <td className="p-3">{u.full_name || t("common.none")}</td>
                <td className="p-3">{u.email}</td>
                <td className="p-3">{t(`roles.${u.role}`)}</td>
                <td className="p-3"><StatusBadges u={u} /></td>
                <td className="p-3">{formatDateTime(u.last_login_at) || t("common.none")}</td>
                <td className="p-3">{actions(u)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {/* Mobile cards */}
      <ul className="grid gap-3 md:hidden">
        {users.data?.map((u) => (
          <li key={u.id} className="rounded-lg border bg-card p-4">
            <div className="font-medium">{u.full_name || u.email}</div>
            <div className="text-sm text-muted-foreground">{u.email} · {t(`roles.${u.role}`)}</div>
            <div className="mt-2"><StatusBadges u={u} /></div>
            <div className="mt-2">{actions(u)}</div>
          </li>
        ))}
      </ul>

      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent title={t("users.new")}><UserForm onDone={() => setCreating(false)} /></DialogContent>
      </Dialog>
      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent title={t("users.editTitle")}>{editing && <UserForm user={editing} onDone={() => setEditing(null)} />}</DialogContent>
      </Dialog>
      <Dialog open={!!resetting} onOpenChange={(o) => !o && setResetting(null)}>
        <DialogContent title={t("users.reset")} description={resetting?.email}>
          {resetting && <ResetForm user={resetting} onDone={() => setResetting(null)} />}
        </DialogContent>
      </Dialog>
      <ConfirmDialog
        open={!!deactivating}
        onOpenChange={(o) => !o && setDeactivating(null)}
        title={t("users.deactivate")}
        message={t("users.deactivateConfirm", { email: deactivating?.email })}
        confirmLabel={t("users.deactivate")}
        destructive
        busy={patch.isPending}
        onConfirm={() => deactivating && patch.mutate({ id: deactivating.id, body: { is_active: false } })}
      />
    </div>
  );
}
