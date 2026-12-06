"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useRouter } from "next/navigation";
import { api, clearToken, getToken, setToken, type UserOut } from "@/lib/api";

interface AuthContextValue {
  user: UserOut | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  isAdmin: boolean;
  isSalesManager: boolean;
  canWriteOpportunities: boolean;
  canTriggerDailyRun: boolean;
  canApproveProposals: boolean;
  canSubmitProposals: boolean;
  canReadProjects: boolean;
  canManageProjects: boolean;
  canDispatchAgent: boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserOut | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  useEffect(() => {
    let cancelled = false;
    async function restore() {
      const token = getToken();
      if (!token) {
        if (!cancelled) setLoading(false);
        return;
      }
      try {
        const me = await api.auth.me();
        if (!cancelled) setUser(me);
      } catch {
        clearToken();
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    restore();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(
    async (username: string, password: string) => {
      const res = await api.auth.login(username, password);
      setToken(res.access_token);
      setUser(res.user);
      router.replace("/dashboard");
    },
    [router]
  );

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
    router.replace("/login");
  }, [router]);

  const value = useMemo<AuthContextValue>(() => {
    const role = user?.role ?? "";
    return {
      user,
      loading,
      login,
      logout,
      isAdmin: role === "admin",
      isSalesManager: role === "sales_manager" || role === "admin",
      canWriteOpportunities: ["admin", "sales_manager", "employee"].includes(role),
      canTriggerDailyRun: ["admin", "sales_manager", "employee"].includes(role),
      canApproveProposals: ["admin", "sales_manager"].includes(role),
      canSubmitProposals: ["admin", "sales_manager"].includes(role),
      canReadProjects: ["admin", "sales_manager", "employee", "technical_reviewer", "readonly"].includes(role),
      canManageProjects: ["admin", "sales_manager", "employee"].includes(role),
      canDispatchAgent: ["admin", "sales_manager"].includes(role),
    };
  }, [user, loading, login, logout]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth باید داخل AuthProvider استفاده شود");
  return ctx;
}
