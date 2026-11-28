import React, { createContext, useContext, useEffect } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AuthStatusResponse, getMe, logout as apiLogout } from "../api/auth";
import { setUnauthorizedHandler } from "../api/client";

interface AuthContextValue {
  isAuthenticated: boolean;
  isLoading: boolean;
  username: string | null;
  refreshAuth: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const { data, isLoading, isError, refetch } = useQuery<AuthStatusResponse>({
    queryKey: ["admin-auth-me"],
    queryFn: getMe,
    retry: false,
    staleTime: 30_000,
  });

  useEffect(() => {
    setUnauthorizedHandler(() => {
      queryClient.setQueryData(["admin-auth-me"], { authenticated: false, username: null });
      navigate("/login", { replace: true });
    });
    return () => setUnauthorizedHandler(null);
  }, [navigate, queryClient]);

  const isAuthenticated = Boolean(!isError && data?.authenticated);
  const username = isAuthenticated ? (data?.username ?? null) : null;

  const refreshAuth = async () => {
    await refetch();
  };

  const logout = async () => {
    try {
      await apiLogout();
    } finally {
      queryClient.setQueryData(["admin-auth-me"], { authenticated: false, username: null });
      queryClient.clear();
      navigate("/login", { replace: true });
    }
  };

  return (
    <AuthContext.Provider value={{ isAuthenticated, isLoading, username, refreshAuth, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth debe usarse dentro de AuthProvider");
  }
  return ctx;
}

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950 text-slate-300">
        Verificando sesión de administrador...
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
}
