import { ApiError, apiFetch } from "./client";

export type TelemetryRecordType = "log" | "error";
export type TelemetryOrigin =
  | "log_interaction"
  | "log_agent_api"
  | "error_agent_api"
  | "error_discord_bot"
  | "error_backoffice";
export const ORIGIN_TO_RECORD_TYPE: Record<TelemetryOrigin, TelemetryRecordType> = {
  log_interaction: "log",
  log_agent_api: "log",
  error_agent_api: "error",
  error_discord_bot: "error",
  error_backoffice: "error",
};
export const TELEMETRY_ORIGINS: TelemetryOrigin[] = [
  "log_interaction",
  "log_agent_api",
  "error_agent_api",
  "error_discord_bot",
  "error_backoffice",
];
export type TelemetrySource = "discord" | "backoffice";
export type TelemetryTimeoutRisk = "ok" | "warning" | "critical";
export type TelemetryExportFormat = "csv" | "json" | "md";

export interface TelemetrySourceRef {
  doc_id?: string | null;
  fuente: string;
  score?: number | null;
}

export interface TelemetryRecord {
  interaction_id: string;
  created_at: string;
  record_type: TelemetryRecordType;
  origin: TelemetryOrigin;
  source?: TelemetrySource | null;
  session_key: string;
  user_id_hash?: string | null;
  query: string;
  query_truncated: boolean;
  response?: string | null;
  response_truncated: boolean;
  intent: string;
  decision: string;
  llm_invoked: boolean;
  persistence_available: boolean;
  latency_ms?: number | null;
  queue_wait_ms?: number | null;
  generation_ms?: number | null;
  timeout_risk: TelemetryTimeoutRisk;
  generation_timeout_budget_ms?: number | null;
  queue_timeout_budget_ms?: number | null;
  generation_timeout_ratio?: number | null;
  queue_timeout_ratio?: number | null;
  retrieved_count: number;
  max_score?: number | null;
  sources: TelemetrySourceRef[];
  executed_tools: string[];
  guardrail_triggered: boolean;
  failure_type?: string | null;
  guardrail_layer?: string | null;
  guardrail_reason?: string | null;
  error_code?: string | null;
}

export interface TelemetryListItem {
  interaction_id: string;
  created_at: string;
  record_type: TelemetryRecordType;
  origin: TelemetryOrigin;
  source?: TelemetrySource | null;
  session_key: string;
  user_id_hash?: string | null;
  query_preview: string;
  response_preview?: string | null;
  intent: string;
  decision: string;
  latency_ms?: number | null;
  timeout_risk: TelemetryTimeoutRisk;
  guardrail_triggered: boolean;
  retrieved_count: number;
  executed_tools: string[];
  query_truncated: boolean;
  response_truncated: boolean;
}

export interface TelemetryListResponse {
  items: TelemetryListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface TelemetrySummary {
  total_interactions: number;
  log_count: number;
  error_count: number;
  avg_latency_ms?: number | null;
  p95_latency_ms?: number | null;
  error_fallback_count: number;
  error_fallback_rate: number;
  guardrail_triggered_count: number;
  timeout_risk_counts: Record<string, number>;
  decision_counts: Record<string, number>;
  origin_counts: Record<string, number>;
  source_counts: Record<string, number>;
}

export interface TelemetryFilterParams {
  from_date?: string;
  to_date?: string;
  record_type?: "all" | TelemetryRecordType;
  origin?: TelemetryOrigin | "";
  source?: TelemetrySource | "";
  decision?: string;
  timeout_risk?: TelemetryTimeoutRisk | "";
  guardrail_triggered?: boolean | "";
  q?: string;
}

export interface TelemetryExportMeta {
  format: TelemetryExportFormat;
  filename: string;
  exportedCount: number;
  totalMatching: number;
  limit: number;
  truncated: boolean;
}

function buildFilterSearchParams(filters: TelemetryFilterParams): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.from_date) params.set("from_date", filters.from_date);
  if (filters.to_date) params.set("to_date", filters.to_date);
  if (filters.record_type && filters.record_type !== "all") {
    params.set("record_type", filters.record_type);
  }
  if (filters.origin) params.set("origin", filters.origin);
  if (filters.source) params.set("source", filters.source);
  if (filters.decision) params.set("decision", filters.decision);
  if (filters.timeout_risk) params.set("timeout_risk", filters.timeout_risk);
  if (filters.guardrail_triggered !== "" && filters.guardrail_triggered !== undefined) {
    params.set("guardrail_triggered", String(filters.guardrail_triggered));
  }
  if (filters.q && filters.q.trim()) params.set("q", filters.q.trim());
  return params;
}

export async function fetchTelemetrySummary(
  filters: TelemetryFilterParams
): Promise<TelemetrySummary> {
  const params = buildFilterSearchParams(filters);
  const qs = params.toString();
  return apiFetch<TelemetrySummary>(`/admin/telemetry/summary${qs ? `?${qs}` : ""}`);
}

export async function fetchTelemetryList(
  filters: TelemetryFilterParams,
  page: number,
  pageSize: number
): Promise<TelemetryListResponse> {
  const params = buildFilterSearchParams(filters);
  params.set("page", String(page));
  params.set("page_size", String(pageSize));
  return apiFetch<TelemetryListResponse>(`/admin/telemetry?${params.toString()}`);
}

export async function fetchTelemetryDetail(interactionId: string): Promise<TelemetryRecord> {
  return apiFetch<TelemetryRecord>(`/admin/telemetry/${encodeURIComponent(interactionId)}`);
}

function extractFilename(contentDisposition: string | null, fallback: string): string {
  if (!contentDisposition) return fallback;
  const match = /filename="?([^";]+)"?/i.exec(contentDisposition);
  return match?.[1] || fallback;
}

async function triggerTelemetryDownload(
  response: Response,
  format: TelemetryExportFormat,
  fallbackBase: string
): Promise<TelemetryExportMeta> {
  if (response.status === 401 && typeof window !== "undefined" && window.location.pathname !== "/login") {
    window.location.assign("/login");
  }

  if (!response.ok) {
    let detail = `Error HTTP ${response.status}`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") {
        detail = data.detail;
      }
    } catch {
      // Ignore non-JSON body
    }
    throw new ApiError(response.status, detail);
  }

  const blob = await response.blob();
  const fallbackName = `${fallbackBase}.${format}`;
  const filename = extractFilename(response.headers.get("Content-Disposition"), fallbackName);

  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);

  return {
    format,
    filename,
    exportedCount: Number(response.headers.get("X-Telemetry-Export-Count") || 0),
    totalMatching: Number(response.headers.get("X-Telemetry-Total-Matching") || 0),
    limit: Number(response.headers.get("X-Telemetry-Limit") || (format === "md" ? 500 : 5000)),
    truncated: response.headers.get("X-Telemetry-Truncated") === "true",
  };
}

export async function exportTelemetryReport(
  format: Exclude<TelemetryExportFormat, "md">,
  filters: TelemetryFilterParams
): Promise<TelemetryExportMeta> {
  const params = buildFilterSearchParams(filters);
  params.set("format", format);

  const response = await fetch(`/admin/telemetry/export?${params.toString()}`, {
    method: "GET",
    credentials: "include",
  });

  return triggerTelemetryDownload(response, format, "telemetria-dmai");
}

export async function exportTelemetrySingle(
  interactionId: string,
  format: TelemetryExportFormat
): Promise<TelemetryExportMeta> {
  const params = new URLSearchParams({ format });
  const response = await fetch(
    `/admin/telemetry/${encodeURIComponent(interactionId)}/export?${params.toString()}`,
    {
      method: "GET",
      credentials: "include",
    }
  );

  return triggerTelemetryDownload(response, format, `telemetria-${interactionId.slice(0, 16)}`);
}

export async function exportTelemetrySelection(
  format: TelemetryExportFormat,
  interactionIds: string[]
): Promise<TelemetryExportMeta> {
  const response = await fetch("/admin/telemetry/export", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      format,
      interaction_ids: interactionIds,
    }),
  });

  const fallbackBase = format === "md" ? "reporte-telemetria-dmai" : "telemetria-seleccion-dmai";
  return triggerTelemetryDownload(response, format, fallbackBase);
}

export async function reportBackofficeError(payload: {
  message: string;
  detail?: string;
  error_code?: string;
  session_key?: string;
}): Promise<void> {
  try {
    await fetch("/admin/telemetry/events", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        origin: "error_backoffice",
        source: "backoffice",
        message: payload.message.slice(0, 8000),
        detail: payload.detail?.slice(0, 16000),
        error_code: payload.error_code?.slice(0, 100),
        session_key: payload.session_key?.slice(0, 200),
      }),
    });
  } catch {
    // Fire-and-forget: never block or crash the Backoffice UI
  }
}
