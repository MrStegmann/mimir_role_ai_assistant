import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  Check,
  Copy,
  Download,
  FileJson,
  FileSpreadsheet,
  FileText,
  ShieldAlert,
} from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  exportTelemetrySingle,
  fetchTelemetryDetail,
  type TelemetryExportFormat,
} from "../api/telemetry";

function formatDate(iso?: string): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("es-ES", {
    timeZone: "UTC",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function formatMs(val?: number | null): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "No aplica";
  return `${val.toFixed(1)} ms`;
}

function formatRatio(val?: number | null): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "No aplica";
  return `${(val * 100).toFixed(1)}%`;
}

function riskBadgeClass(risk: string): string {
  if (risk === "critical") return "border-rose-500/40 bg-rose-500/15 text-rose-300";
  if (risk === "warning") return "border-amber-500/40 bg-amber-500/15 text-amber-300";
  return "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";
}

interface LocationState {
  fromSearch?: string;
}

export function TelemetryDetailPage() {
  const { interactionId } = useParams<{ interactionId: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const [copiedField, setCopiedField] = useState<"query" | "response" | null>(null);
  const [exportingFormat, setExportingFormat] = useState<TelemetryExportFormat | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const fromSearch = (location.state as LocationState | null)?.fromSearch || "";
  const backTarget = fromSearch ? `/telemetry${fromSearch}` : "/telemetry";

  const detailQuery = useQuery({
    queryKey: ["telemetry-detail", interactionId],
    queryFn: () => fetchTelemetryDetail(interactionId!),
    enabled: Boolean(interactionId),
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false;
      return failureCount < 1;
    },
  });

  const handleCopy = async (field: "query" | "response", text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedField(field);
      window.setTimeout(() => {
        setCopiedField((prev) => (prev === field ? null : prev));
      }, 1800);
    } catch {
      // Clipboard API may be unavailable in restricted contexts
    }
  };

  const handleDownload = async (format: TelemetryExportFormat) => {
    if (!interactionId) return;
    setExportError(null);
    setExportingFormat(format);
    try {
      await exportTelemetrySingle(interactionId, format);
    } catch (err) {
      setExportError(
        err instanceof Error ? err.message : "No se pudo descargar el archivo de la interacción."
      );
    } finally {
      setExportingFormat(null);
    }
  };

  const record = detailQuery.data;
  const isNotFound =
    !interactionId || (detailQuery.error instanceof ApiError && detailQuery.error.status === 404);

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-4 py-6">
      <div className="flex flex-col gap-3 border-b border-slate-800 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <button
            type="button"
            onClick={() => navigate(backTarget)}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Volver atrás
          </button>
          <h1 className="pt-1 text-xl font-bold text-slate-100">Detalle de interacción</h1>
          <p className="break-all font-mono text-xs text-slate-400">{interactionId || "—"}</p>
        </div>

        {record && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={exportingFormat !== null}
              onClick={() => void handleDownload("json")}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
            >
              <FileJson className="h-3.5 w-3.5" />
              {exportingFormat === "json" ? "Descargando..." : "Descargar JSON"}
            </button>
            <button
              type="button"
              disabled={exportingFormat !== null}
              onClick={() => void handleDownload("csv")}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
            >
              <FileSpreadsheet className="h-3.5 w-3.5" />
              {exportingFormat === "csv" ? "Descargando..." : "Descargar CSV"}
            </button>
            <button
              type="button"
              disabled={exportingFormat !== null}
              onClick={() => void handleDownload("md")}
              className="inline-flex items-center gap-1.5 rounded-md border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-200 transition hover:bg-amber-500/25 disabled:opacity-50"
            >
              <FileText className="h-3.5 w-3.5" />
              {exportingFormat === "md" ? "Generando..." : "Reporte profesional (.md)"}
            </button>
          </div>
        )}
      </div>

      {exportError && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300"
        >
          {exportError}
        </div>
      )}

      {detailQuery.isLoading && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 px-6 py-12 text-center text-sm text-slate-400">
          Cargando detalle de la interacción...
        </div>
      )}

      {!detailQuery.isLoading && isNotFound && (
        <div
          role="alert"
          className="rounded-lg border border-slate-800 bg-slate-900/60 px-6 py-12 text-center"
        >
          <Download className="mx-auto mb-3 h-8 w-8 text-slate-500" />
          <h2 className="text-base font-semibold text-slate-100">Registro no encontrado</h2>
          <p className="mt-1 text-sm text-slate-400">
            La interacción solicitada no existe, el identificador es inválido o fue eliminada por
            la política de retención.
          </p>
          <Link
            to={backTarget}
            className="mt-4 inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Volver al listado de Telemetría
          </Link>
        </div>
      )}

      {!detailQuery.isLoading && !isNotFound && detailQuery.isError && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300"
        >
          {detailQuery.error instanceof Error
            ? detailQuery.error.message
            : "No se pudo cargar el detalle de la interacción."}
        </div>
      )}

      {record && (
        <div className="space-y-5">
          {/* Metadata */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
              <div className="text-[11px] uppercase tracking-wide text-slate-400">Fecha (UTC)</div>
              <div className="mt-1 font-mono text-xs text-slate-100">
                {formatDate(record.created_at)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
              <div className="text-[11px] uppercase tracking-wide text-slate-400">
                Tipo / Origen
              </div>
              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                <span
                  className={`rounded border px-2 py-0.5 text-[11px] font-semibold uppercase ${
                    record.record_type === "error"
                      ? "border-rose-500/40 bg-rose-500/15 text-rose-300"
                      : "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                  }`}
                >
                  {record.record_type}
                </span>
                <span className="rounded border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200">
                  {record.origin}
                </span>
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
              <div className="text-[11px] uppercase tracking-wide text-slate-400">Decisión</div>
              <div className="mt-1 font-mono text-xs text-slate-100">{record.decision}</div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
              <div className="text-[11px] uppercase tracking-wide text-slate-400">
                Riesgo de timeout
              </div>
              <div className="mt-1">
                <span
                  className={`rounded border px-2 py-0.5 text-xs font-medium ${riskBadgeClass(
                    record.timeout_risk
                  )}`}
                >
                  {record.timeout_risk}
                </span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
              <div className="text-[11px] uppercase tracking-wide text-slate-400">Canal</div>
              <div className="mt-1 text-xs text-slate-200">
                {record.source ? (
                  <span className="rounded border border-indigo-500/30 bg-indigo-500/15 px-2 py-0.5 text-xs font-medium text-indigo-300">
                    {record.source}
                  </span>
                ) : (
                  <span className="italic text-slate-500">No aplica</span>
                )}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
              <div className="text-[11px] uppercase tracking-wide text-slate-400">Sesión</div>
              <div className="mt-1 break-all font-mono text-xs text-slate-200">
                {record.session_key}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
              <div className="text-[11px] uppercase tracking-wide text-slate-400">
                Usuario seudonimizado (user_id_hash)
              </div>
              <div className="mt-1 break-all font-mono text-xs text-slate-200">
                {record.user_id_hash || "No aplica"}
              </div>
            </div>
          </div>

          {/* Query */}
          <section className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">Pregunta del usuario</h2>
              <div className="flex items-center gap-2">
                {record.query_truncated && (
                  <span className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                    Pregunta truncada
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => void handleCopy("query", record.query)}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
                >
                  {copiedField === "query" ? (
                    <>
                      <Check className="h-3 w-3 text-emerald-400" />
                      Copiada
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3" />
                      Copiar pregunta
                    </>
                  )}
                </button>
              </div>
            </div>
            <pre className="whitespace-pre-wrap break-words rounded-lg border border-slate-800 bg-slate-950 p-4 font-sans text-sm text-slate-100">
              {record.query}
            </pre>
          </section>

          {/* Response */}
          <section className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">Respuesta del asistente</h2>
              <div className="flex items-center gap-2">
                {record.response_truncated && (
                  <span className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                    Respuesta truncada
                  </span>
                )}
                {record.response && (
                  <button
                    type="button"
                    onClick={() => void handleCopy("response", record.response!)}
                    className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
                  >
                    {copiedField === "response" ? (
                      <>
                        <Check className="h-3 w-3 text-emerald-400" />
                        Copiada
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" />
                        Copiar respuesta
                      </>
                    )}
                  </button>
                )}
              </div>
            </div>
            {record.response ? (
              <pre className="whitespace-pre-wrap break-words rounded-lg border border-slate-800 bg-slate-950 p-4 font-sans text-sm text-slate-100">
                {record.response}
              </pre>
            ) : (
              <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-4 text-sm italic text-slate-400">
                Sin respuesta generada (interacción interrumpida, timeout o error).
              </div>
            )}
          </section>

          {/* Latencies & budgets */}
          <section className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
            <h2 className="mb-3 text-sm font-semibold text-slate-100">
              Latencias y presupuesto de timeout
            </h2>
            <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
              <div>
                <div className="text-slate-400">Latencia total</div>
                <div className="font-mono text-slate-100">{formatMs(record.latency_ms)}</div>
              </div>
              <div>
                <div className="text-slate-400">Espera en cola</div>
                <div className="font-mono text-slate-100">{formatMs(record.queue_wait_ms)}</div>
              </div>
              <div>
                <div className="text-slate-400">Generación LLM</div>
                <div className="font-mono text-slate-100">{formatMs(record.generation_ms)}</div>
              </div>
              <div>
                <div className="text-slate-400">LLM invocado</div>
                <div className="text-slate-100">{record.llm_invoked ? "Sí" : "No"}</div>
              </div>
              <div>
                <div className="text-slate-400">Presupuesto cola</div>
                <div className="font-mono text-slate-200">
                  {formatMs(record.queue_timeout_budget_ms)}
                </div>
              </div>
              <div>
                <div className="text-slate-400">Ratio cola</div>
                <div className="font-mono text-slate-200">
                  {formatRatio(record.queue_timeout_ratio)}
                </div>
              </div>
              <div>
                <div className="text-slate-400">Presupuesto generación</div>
                <div className="font-mono text-slate-200">
                  {formatMs(record.generation_timeout_budget_ms)}
                </div>
              </div>
              <div>
                <div className="text-slate-400">Ratio generación</div>
                <div className="font-mono text-slate-200">
                  {formatRatio(record.generation_timeout_ratio)}
                </div>
              </div>
            </div>
          </section>

          {/* Sources */}
          <section className="space-y-2">
            <h2 className="text-sm font-semibold text-slate-100">
              Fuentes recuperadas ({record.retrieved_count})
            </h2>
            {record.sources.length === 0 ? (
              <p className="text-xs text-slate-400">No aplica</p>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-900/70">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 bg-slate-900 text-[11px] uppercase text-slate-400">
                    <tr>
                      <th className="px-3 py-2">doc_id</th>
                      <th className="px-3 py-2">Fuente</th>
                      <th className="px-3 py-2 text-right">Puntuación</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {record.sources.map((src, idx) => (
                      <tr key={`${src.doc_id || "src"}-${idx}`}>
                        <td className="px-3 py-2 font-mono text-slate-300">
                          {src.doc_id || "—"}
                        </td>
                        <td className="px-3 py-2 text-slate-100">{src.fuente}</td>
                        <td className="px-3 py-2 text-right font-mono text-slate-300">
                          {src.score !== null && src.score !== undefined
                            ? src.score.toFixed(4)
                            : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Executed tools */}
          <section className="space-y-2">
            <h2 className="text-sm font-semibold text-slate-100">Herramientas y flujos ejecutados</h2>
            {record.executed_tools.length === 0 ? (
              <p className="text-xs text-slate-400">No aplica</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {record.executed_tools.map((tool) => (
                  <span
                    key={tool}
                    className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 font-mono text-xs text-slate-200"
                  >
                    {tool}
                  </span>
                ))}
              </div>
            )}
          </section>

          {/* Guardrails & Failures */}
          {(record.guardrail_triggered ||
            record.failure_type ||
            record.guardrail_layer ||
            record.guardrail_reason ||
            record.error_code) && (
            <section className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4">
              <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-amber-200">
                <ShieldAlert className="h-4 w-4" />
                Guardrails y diagnóstico de fallo
              </div>
              <dl className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
                <div>
                  <dt className="text-amber-300/80">Guardrail activado</dt>
                  <dd className="text-amber-100">{record.guardrail_triggered ? "Sí" : "No"}</dd>
                </div>
                <div>
                  <dt className="text-amber-300/80">Tipo de fallo</dt>
                  <dd className="font-mono text-amber-100">{record.failure_type || "—"}</dd>
                </div>
                <div>
                  <dt className="text-amber-300/80">Capa afectada</dt>
                  <dd className="font-mono text-amber-100">{record.guardrail_layer || "—"}</dd>
                </div>
                <div>
                  <dt className="text-amber-300/80">Código de error</dt>
                  <dd className="font-mono text-amber-100">{record.error_code || "—"}</dd>
                </div>
                {record.guardrail_reason && (
                  <div className="sm:col-span-2">
                    <dt className="text-amber-300/80">Motivo</dt>
                    <dd className="text-amber-100">{record.guardrail_reason}</dd>
                  </div>
                )}
              </dl>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
