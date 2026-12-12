import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import { AuthShell } from "@/components/AuthShell";
import { Button } from "@/components/ui/button";
import { Field, FormError } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { api, ApiError, type Me } from "@/lib/api";
import { emailError } from "@/lib/validation";

export function LoginPage() {
  const { t } = useTranslation();
  const { setUser } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [needTotp, setNeedTotp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string | undefined>>({});
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const fe = { email: emailError(email), password: password ? undefined : t("common.required") };
    setFieldErrors(fe);
    if (fe.email || fe.password) return;
    setBusy(true);
    setError(null);
    try {
      const me = await api<Me>("/auth/login", { method: "POST", json: { email, password, totp_code: needTotp ? totp : undefined } });
      setUser(me);
      const from = (loc.state as { from?: string } | null)?.from ?? "/";
      nav(me.must_change_password ? "/wachtwoord-wijzigen" : from, { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.code === "totp_required") {
        setNeedTotp(true);
      } else {
        setError(err instanceof ApiError ? err.message : t("common.error"));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title={t("login.title")}>
      <form onSubmit={submit} className="grid gap-4" noValidate>
        <FormError message={error} />
        <Field id="email" label={t("login.email")} error={fieldErrors.email}>
          <Input type="email" autoComplete="username" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field id="password" label={t("login.password")} error={fieldErrors.password}>
          <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        {needTotp && (
          <Field id="totp" label={t("login.totp")} hint={t("login.totpHint")}>
            <Input inputMode="numeric" autoComplete="one-time-code" autoFocus maxLength={6} value={totp}
                   onChange={(e) => setTotp(e.target.value.replace(/\D/g, ""))} />
          </Field>
        )}
        <Button type="submit" disabled={busy}>{busy ? t("common.loading") : t("login.submit")}</Button>
        <Link to="/wachtwoord-vergeten" className="text-center text-sm text-primary underline-offset-4 hover:underline">{t("login.forgot")}</Link>
      </form>
    </AuthShell>
  );
}
