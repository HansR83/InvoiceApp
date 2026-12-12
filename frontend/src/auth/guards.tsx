import { Navigate, Outlet, useLocation } from "react-router-dom";
import type { Role } from "@/lib/api";
import { useAuth } from "./AuthProvider";

export function RequireAuth() {
  const { user, isLoading } = useAuth();
  const loc = useLocation();
  if (isLoading) return <div className="p-8 text-muted-foreground">Laden…</div>;
  if (!user) return <Navigate to="/inloggen" replace state={{ from: loc.pathname }} />;
  if (user.must_change_password && loc.pathname !== "/wachtwoord-wijzigen") return <Navigate to="/wachtwoord-wijzigen" replace />;
  return <Outlet />;
}

/** UI-only convenience. The backend enforces every role check itself. */
export function RequireRole({ roles }: { roles: Role[] }) {
  const { hasRole } = useAuth();
  if (!hasRole(...roles)) return <Navigate to="/" replace />;
  return <Outlet />;
}
