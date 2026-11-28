import { apiFetch } from "./client";

export interface AuthStatusResponse {
  authenticated: boolean;
  username: string | null;
  expires_at?: string | null;
}

export async function login(username: string, password: string): Promise<AuthStatusResponse> {
  return apiFetch<AuthStatusResponse>(
    "/admin/auth/login",
    {
      method: "POST",
      body: JSON.stringify({ username, password }),
    },
    { skipUnauthorizedRedirect: true }
  );
}

export async function logout(): Promise<AuthStatusResponse> {
  return apiFetch<AuthStatusResponse>(
    "/admin/auth/logout",
    { method: "POST" },
    { skipUnauthorizedRedirect: true }
  );
}

export async function getMe(): Promise<AuthStatusResponse> {
  return apiFetch<AuthStatusResponse>(
    "/admin/auth/me",
    { method: "GET" },
    { skipUnauthorizedRedirect: true }
  );
}
