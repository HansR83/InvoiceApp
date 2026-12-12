import { useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/auth/AuthProvider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FormError, FormSuccess } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { ChangePasswordForm } from "./PasswordPages";

function TwoFactor() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const qc = useQueryClient();
  const [setup, setSetup] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [pw, setPw] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);

  const run = async (fn: () => Promise<{ message?: string } | unknown>) => {
    setError(null); setOk(null);
    try {
      const r = (await fn()) as { message?: string };
      if (r?.message) setOk(r.message);
      await qc.invalidateQueries({ queryKey: ["me"] });
    } catch (e) { setError(e instanceof ApiError ? e.message : t("common.error")); }
  };

  return (
    <Card>
      <CardHeader><CardTitle>{t("profile.twofaTitle")}</CardTitle></CardHeader>
      <CardContent className="grid gap-4">
        <FormError message={error} />
        <FormSuccess message={ok} />
        {user?.totp_enabled ? (
          <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); run(() => api("/auth/totp/disable", { method: "POST", json: { password: pw } })); }}>
            <p className="text-sm">{t("profile.twofaOn")}</p>
            <Field id="tf-pw" label={t("profile.confirmPassword")}>
              <Input type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} />
            </Field>
            <Button variant="destructive" type="submit">{t("profile.disable")}</Button>
          </form>
        ) : setup ? (
          <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); run(async () => { const r = await api("/auth/totp/confirm", { method: "POST", json: { code } }); setSetup(null); return r; }); }}>
            <p className="text-sm">{t("profile.scan")}</p>
            <div className="w-fit rounded bg-white p-3"><QRCodeSVG value={setup.otpauth_uri} size={176} /></div>
            <code className="break-all rounded bg-muted p-2 text-sm">{setup.secret}</code>
            <Field id="tf-code" label={t("profile.code")}>
              <Input inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            </Field>
            <Button type="submit">{t("common.confirm")}</Button>
          </form>
        ) : (
          <>
            <p className="text-sm text-muted-foreground">{t("profile.twofaOff")}</p>
            <Button className="w-fit" onClick={() => run(async () => setSetup(await api("/auth/totp/setup", { method: "POST" })))}>{t("profile.enable")}</Button>
          </>
        )}
      </CardContent>
    </Card>
  );
}

export function ProfilePage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("profile.title")}</h1>
        <p className="text-sm text-muted-foreground">{user?.email} · {user && t(`roles.${user.role}`)}</p>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>{t("password.changeTitle")}</CardTitle></CardHeader>
          <CardContent><ChangePasswordForm /></CardContent>
        </Card>
        <TwoFactor />
      </div>
    </div>
  );
}
