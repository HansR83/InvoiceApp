import type { Messages } from "./nl";

// English is prepared for later; missing keys fall back to Dutch.
const en: Partial<Record<keyof Messages, unknown>> = {
  nav: { dashboard: "Dashboard", users: "Users", audit: "Audit log", profile: "My account", logout: "Log out", menu: "Menu", theme: "Dark/light theme" },
  login: { title: "Log in", email: "Email", password: "Password", submit: "Log in", forgot: "Forgot password?", totp: "Authenticator code", totpHint: "Enter the 6-digit code from your authenticator app." },
};
export default en;
