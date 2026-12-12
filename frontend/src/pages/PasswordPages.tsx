import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { AuthShell } from "@/components/AuthShell";
import { Button } from "@/components/ui/button";
import { Field, FormError, FormSuccess } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { emailError, passwordError } from "@/lib/validation";

function useNewPassword() {
  const { t } = useTranslation();
  const [pw, setPw] = useState("");
  const [repeat, setRepeat] = useState("");
  const [errors, setErrors] = useState<{ pw?: string; repeat?: string }>({});
  const validate = () => {
    const e = { pw: passwordError(pw), repeat: pw !== repeat ? t("password.mismatch") : undefined };
    setErrors(e);
    return !e.pw && !e.repeat;
  };
  const fields = (
    <>
      <Field id="new-password" label={t("password.new")} hint={t("password.rules")} error={errors.pw}>
        <Input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} />
      </Field>
      <Field id="repeat-password" label={t("password.repeat")} error={errors.repeat}>
        <Input type="password" autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} />
      </Field>
    </>
  );
  return { pw, validate, fields };
}

export function ChangePasswordForm({ onDone }: { onDone?: () => void }) {
  const { t } = useTranslation();
  const [current, setCurrent] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const np = useNewPassword();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!np.validate()) return;
    setBusy(true); setError(null); setOk(null);
    try {
      const r = await api<{ message: string }>("/auth/change-password", { method: "POST", json: { current_password: current, new_password: np.pw } });
      setOk(r.message);
      onDone?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("common.error"));
    } finally { setBusy(false); }
  }

  return (
    <form onSubmit={submit} className="grid gap-4" noValidate>
      <FormError message={error} />
      <FormSuccess message={ok} />
      <Field id="current-password" label={t("password.current")}>
        <Input type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
      </Field>
      {np.fields}
      <Button type="submit" disabled={busy}>{t("password.changeTitle")}</Button>
    </form>
  );
}

export function ForcedChangePasswordPage() {
  const { t } = useTranslation();
  const { user, setUser } = useAuth();
  const nav = useNavigate();
  return (
    <AuthShell title={t("password.changeTitle")}>
      {user?.must_change_password && <p className="mb-4 text-sm text-muted-foreground">{t("password.forcedHint")}</p>}
      <ChangePasswordForm onDone={() => { if (user) setUser({ ...user, must_change_password: false }); nav("/", { replace: true }); }} />
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [err, setErr] = useState<string | undefined>();
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const fe = emailError(email);
    setErr(fe);
    if (fe) return;
    setError(null);
    try {
      const r = await api<{ message: string }>("/auth/forgot-password", { method: "POST", json: { email } });
      setOk(r.message);
    } catch (e2) {
      setError(e2 instanceof ApiError ? e2.message : t("common.error"));
    }
  }

  return (
    <AuthShell title={t("password.forgotTitle")}>
      <form onSubmit={submit} className="grid gap-4" noValidate>
        <p className="text-sm text-muted-foreground">{t("password.forgotHint")}</p>
        <FormError message={error} />
        <FormSuccess message={ok} />
        <Field id="email" label={t("login.email")} error={err}>
          <Input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Button type="submit">{t("password.sendLink")}</Button>
        <Link to="/inloggen" className="text-center text-sm text-primary hover:underline">{t("password.backToLogin")}</Link>
      </form>
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const np = useNewPassword();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!np.validate()) return;
    setError(null);
    try {
      const r = await api<{ message: string }>("/auth/reset-password", { method: "POST", json: { token: params.get("token") ?? "", new_password: np.pw } });
      setOk(r.message);
    } catch (e2) {
      setError(e2 instanceof ApiError ? e2.message : t("common.error"));
    }
  }

  return (
    <AuthShell title={t("password.resetTitle")}>
      <form onSubmit={submit} className="grid gap-4" noValidate>
        <FormError message={error} />
        <FormSuccess message={ok} />
        {!ok && np.fields}
        {!ok && <Button type="submit">{t("common.save")}</Button>}
        <Link to="/inloggen" className="text-center text-sm text-primary hover:underline">{t("password.backToLogin")}</Link>
      </form>
    </AuthShell>
  );
}
