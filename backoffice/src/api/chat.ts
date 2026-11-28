import { apiFetch } from "./client";

export interface AdminSession {
  session_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface RetrievedChunkDebug {
  chunk_id: string;
  fuente: string;
  score: number;
  text: string;
}

export type TimeoutRiskLevel = "ok" | "warning" | "critical";

export interface ChatDebugMetadata {
  intent: string;
  decision: string;
  llm_invoked: boolean;
  max_score?: number | null;
  sources: string[];
  retrieved_chunks: RetrievedChunkDebug[];
  latency_ms?: number | null;
  queue_wait_ms?: number | null;
  generation_ms?: number | null;
  retrieval_scores?: number[];
  guardrail_triggered?: boolean;
  generation_timeout_budget_ms?: number | null;
  queue_timeout_budget_ms?: number | null;
  generation_timeout_ratio?: number | null;
  queue_timeout_ratio?: number | null;
  timeout_risk?: TimeoutRiskLevel;
}

export interface AdminChatMessage {
  message_id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  debug?: ChatDebugMetadata | null;
}

export interface AdminChatResponse {
  session: AdminSession;
  user_message: AdminChatMessage;
  assistant_message: AdminChatMessage;
}

export async function listSessions(): Promise<AdminSession[]> {
  return apiFetch<AdminSession[]>("/admin/sessions");
}

export async function createSession(title?: string): Promise<AdminSession> {
  return apiFetch<AdminSession>("/admin/sessions", {
    method: "POST",
    body: JSON.stringify(title ? { title } : {}),
  });
}

export async function renameSession(sessionId: string, title: string): Promise<AdminSession> {
  return apiFetch<AdminSession>(`/admin/sessions/${encodeURIComponent(sessionId)}`, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export async function deleteSession(sessionId: string): Promise<void> {
  return apiFetch<void>(`/admin/sessions/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
  });
}

export async function listMessages(sessionId: string): Promise<AdminChatMessage[]> {
  return apiFetch<AdminChatMessage[]>(`/admin/sessions/${encodeURIComponent(sessionId)}/messages`);
}

export async function sendChatMessage(sessionId: string, query: string): Promise<AdminChatResponse> {
  return apiFetch<AdminChatResponse>(`/admin/sessions/${encodeURIComponent(sessionId)}/chat`, {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}
