import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";

/** Route-based tabs: each tab is a link, so tabs are bookmarkable and keyboard-accessible. */
export function TabLinks({ tabs }: { tabs: { to: string; label: string; end?: boolean }[] }) {
  return (
    <nav className="flex gap-1 overflow-x-auto border-b" aria-label="Tabbladen">
      {tabs.map((t) => (
        <NavLink
          key={t.to}
          to={t.to}
          end={t.end}
          className={({ isActive }) =>
            cn("whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium",
               isActive ? "border-primary text-primary" : "border-transparent text-muted-foreground hover:text-foreground")
          }
        >
          {t.label}
        </NavLink>
      ))}
    </nav>
  );
}
