import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect } from "react";
import { api, ApiError, setUnauthorizedHandler, type Me, type Role } from "@/lib/api";

interface AuthState {
  user: Me | null;
  isLoading: boolean;
  setUser: (u: Me | null) => void;
  logout: () => Promise<void>;
  hasRole: (...roles: Role[]) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        return await api<Me>("/auth/me");
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    staleTime: 60_000,
    retry: false,
  });

  useEffect(() => {
    setUnauthorizedHandler(() => qc.setQueryData(["me"], null));
  }, [qc]);

  const user = me.data ?? null;
  const value: AuthState = {
    user,
    isLoading: me.isLoading,
    setUser: (u) => qc.setQueryData(["me"], u),
    logout: async () => {
      try { await api("/auth/logout", { method: "POST" }); } catch { /* already logged out */ }
      qc.clear();
      qc.setQueryData(["me"], null);
    },
    hasRole: (...roles) => !!user && roles.includes(user.role),
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
