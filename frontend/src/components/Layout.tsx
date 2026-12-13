import { BookOpen, CalendarRange, Receipt, BookUser, FileInput, FileText, Landmark, LineChart, Package, ClipboardList, LayoutDashboard, LogOut, Menu, Moon, Settings, Sun, User as UserIcon, Users, X } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "@/auth/AuthProvider";
import type { Role } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Button } from "./ui/button";

interface NavItem { to: string; label: string; icon: typeof Users; roles?: Role[] }

function toggleTheme() {
  const dark = document.documentElement.classList.toggle("dark");
  localStorage.setItem("theme", dark ? "dark" : "light");
}

export function Layout() {
  const { t } = useTranslation();
  const { user, logout, hasRole } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);

  const allItems: NavItem[] = [
    { to: "/", label: t("nav.dashboard"), icon: LayoutDashboard },
    { to: "/facturen", label: t("nav.invoices"), icon: FileText },
    { to: "/inkoop", label: t("nav.purchases"), icon: FileInput },
    { to: "/balans", label: t("nav.balance"), icon: Landmark },
    { to: "/rapportages", label: t("nav.reports"), icon: LineChart },
    { to: "/btw", label: t("nav.vat"), icon: Receipt },
    { to: "/journaal", label: t("nav.journal"), icon: BookOpen },
    { to: "/boekjaren", label: t("nav.years"), icon: CalendarRange },
    { to: "/relaties", label: t("nav.relations"), icon: BookUser },
    { to: "/artikelen", label: t("nav.items"), icon: Package },
    { to: "/instellingen", label: t("nav.settings"), icon: Settings },
    { to: "/gebruikers", label: t("nav.users"), icon: Users, roles: ["admin"] },
    { to: "/auditlog", label: t("nav.audit"), icon: ClipboardList, roles: ["admin", "boekhouder"] },
    { to: "/account", label: t("nav.profile"), icon: UserIcon },
  ];
  const items = allItems.filter((i) => !i.roles || hasRole(...i.roles));

  const navList = (
    <nav aria-label="Hoofdmenu" className="flex flex-col gap-1">
      {items.map((i) => (
        <NavLink
          key={i.to}
          to={i.to}
          end={i.to === "/"}
          onClick={() => setOpen(false)}
          className={({ isActive }) =>
            cn("flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium hover:bg-muted",
               isActive && "bg-muted text-primary")
          }
        >
          <i.icon className="h-4 w-4" aria-hidden />
          {i.label}
        </NavLink>
      ))}
    </nav>
  );

  const footer = (
    <div className="mt-auto flex flex-col gap-2 border-t pt-4">
      <div className="px-3 text-xs text-muted-foreground">
        <div className="truncate font-medium text-foreground">{user?.full_name || user?.email}</div>
        <div>{user && t(`roles.${user.role}`)}</div>
      </div>
      <div className="flex gap-1">
        <Button variant="ghost" size="icon" onClick={toggleTheme} aria-label={t("nav.theme")}>
          <Sun className="hidden dark:block" /><Moon className="dark:hidden" />
        </Button>
        <Button variant="ghost" className="flex-1 justify-start" onClick={async () => { await logout(); nav("/inloggen"); }}>
          <LogOut /> {t("nav.logout")}
        </Button>
      </div>
    </div>
  );

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[15rem_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:p-2">Naar inhoud</a>
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-dvh flex-col gap-6 border-r bg-card p-4 md:flex">
        <div className="px-3 text-lg font-semibold">{t("app.name")}</div>
        {navList}
        {footer}
      </aside>
      {/* Mobile top bar + drawer */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b bg-card px-4 py-2 md:hidden">
        <span className="font-semibold">{t("app.name")}</span>
        <Button variant="ghost" size="icon" aria-label={t("nav.menu")} aria-expanded={open} onClick={() => setOpen(true)}>
          <Menu />
        </Button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 md:hidden" role="dialog" aria-modal="true" aria-label={t("nav.menu")}>
          <div className="absolute inset-0 bg-black/50" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 flex w-72 flex-col gap-6 bg-card p-4 shadow-xl">
            <div className="flex items-center justify-between px-3">
              <span className="text-lg font-semibold">{t("app.name")}</span>
              <Button variant="ghost" size="icon" aria-label={t("common.close")} onClick={() => setOpen(false)}><X /></Button>
            </div>
            {navList}
            {footer}
          </div>
        </div>
      )}
      <main id="main" className="mx-auto w-full max-w-6xl p-4 md:p-8">
        <Outlet />
        <p className="mt-12 border-t pt-4 text-xs text-muted-foreground">{t("app.disclaimer")}</p>
      </main>
    </div>
  );
}
