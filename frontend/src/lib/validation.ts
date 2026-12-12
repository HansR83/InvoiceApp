import i18n from "@/i18n";

export function passwordError(pw: string): string | undefined {
  if (pw.length < 12) return i18n.t("password.tooShort");
  if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return i18n.t("password.needsMix");
  return undefined;
}

export function emailError(v: string): string | undefined {
  if (!v.trim()) return i18n.t("common.required");
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim())) return i18n.t("common.invalidEmail");
  return undefined;
}
