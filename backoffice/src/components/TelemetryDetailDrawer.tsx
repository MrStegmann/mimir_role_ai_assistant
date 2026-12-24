import { Check, Copy, X } from "lucide-react";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import type { TelemetryRecord } from "../api/telemetry";

interface TelemetryDetailDrawerProps {
  record?: TelemetryRecord;
  isLoading: boolean;
  error?: string | null;
  onClose: () => void;
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard API may be unavailable in restricted contexts
    }
  };

  return (
    <button
      type="button"
      onClick={() => void handleCopy()}
      aria-label={label}
      className="flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-slate-300 transition hover:bg-slate-700"
    >
      {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
      {copied ? "Copiado" : "Copiar"}
    </button>
  );
}

function MetaRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-slate-800/80 py-1.5 text-xs">
      <span className="shrink-0 text-slate-400">{label}</span>
      <span className="break-all text-right font-mono text-slate-200">{value}</span>
    </div>
  );
}

function fmtMs(val?: number | null): string {
  if (val === null || val === undefined) return "No aplica";
  return `${Math.round(val)} ms`;
}

function fmtRatio(val?: number | null): string {
  if (val === null || val === undefined) return "No aplica";
  return `${(val * 100).toFixed(1)}%`;
}

export function TelemetryDetailDrawer({
  record,
  isLoading,
  error,
  onClose,
}: TelemetryDetailDrawerProps) {
  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Detalle de interacción"
    >
      <div className="flex h-full w-full max-w-2xl flex-col border-l border-slate-800 bg-slate-950 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-100">Detalle de interacción</h2>
            {record && (
              <p className="mt-0.5 font-mono text-xs text-slate-400">{record.interaction_id}</p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar detalle"
            className="rounded-md p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {isLoading && (
            <div className="space-y-3" aria-busy="true">
              <div className="h-24 animate-pulse rounded-lg bg-slate-900" />
              <div className="h-36 animate-pulse rounded-lg bg-slate-900" />
              <div className="h-44 animate-pulse rounded-lg bg-slate-900" />
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-300"
            >
              {error}
            </div>
          )}

          {record && (
            <>
              <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                      Pregunta del usuario
                    </h3>
                    {record.query_truncated && (
                      <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
                        Truncada
                      </span>
                    )}
                  </div>
                  <CopyButton text={record.query} label="Copiar pregunta" />
                </div>
                <p className="whitespace-pre-wrap text-sm text-slate-100">{record.query}</p>
              </section>

              <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                      Respuesta del LLM
                    </h3>
                    {record.response_truncated && (
                      <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
                        Truncada
                      </span>
                    )}
                  </div>
                  {record.response && (
                    <CopyButton text={record.response} label="Copiar respuesta" />
                  )}
                </div>
                {record.response ? (
                  <div className="prose prose-invert prose-sm max-w-none text-slate-100">
                    <ReactMarkdown>{record.response}</ReactMarkdown>
                  </div>
                ) : (
                  <p className="text-sm italic text-slate-500">
                    No aplica (no se generó respuesta en este turno).
                  </p>
                )}
              </section>

              <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Metadatos de ejecución
                </h3>
                <MetaRow label="Timestamp (UTC)" value={record.created_at} />
                <MetaRow label="Origen" value={record.source} />
                <MetaRow label="Sesión" value={record.session_key} />
                <MetaRow label="Usuario (hash)" value={record.user_id_hash || "No aplica"} />
                <MetaRow label="Intención" value={record.intent} />
                <MetaRow label="Decisión" value={record.decision} />
                <MetaRow label="LLM invocado" value={record.llm_invoked ? "Sí" : "No"} />
                <MetaRow
                  label="Persistencia disponible"
                  value={record.persistence_available ? "Sí" : "No"}
                />
                <MetaRow label="Latencia total" value={fmtMs(record.latency_ms)} />
                <MetaRow label="Espera en cola" value={fmtMs(record.queue_wait_ms)} />
                <MetaRow label="Generación LLM" value={fmtMs(record.generation_ms)} />
                <MetaRow label="Riesgo timeout" value={record.timeout_risk} />
                <MetaRow
                  label="Presupuesto generación"
                  value={fmtMs(record.generation_timeout_budget_ms)}
                />
                <MetaRow
                  label="Presupuesto cola"
                  value={fmtMs(record.queue_timeout_budget_ms)}
                />
                <MetaRow
                  label="Uso presupuesto generación"
                  value={fmtRatio(record.generation_timeout_ratio)}
                />
                <MetaRow
                  label="Uso presupuesto cola"
                  value={fmtRatio(record.queue_timeout_ratio)}
                />
              </section>

              <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Herramientas / flujos ejecutados
                </h3>
                {record.executed_tools.length === 0 ? (
                  <p className="text-xs text-slate-500">No aplica</p>
                ) : (
                  <div className="flex flex-wrap gap-1.5">
                    {record.executed_tools.map((tool) => (
                      <span
                        key={tool}
                        className="rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-xs text-amber-300"
                      >
                        {tool}
                      </span>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Fuentes recuperadas ({record.retrieved_count})
                  {record.max_score !== null && record.max_score !== undefined
                    ? ` · max score ${record.max_score.toFixed(4)}`
                    : ""}
                </h3>
                {record.sources.length === 0 ? (
                  <p className="text-xs text-slate-500">No aplica</p>
                ) : (
                  <ul className="space-y-1.5">
                    {record.sources.map((src, idx) => (
                      <li
                        key={`${src.doc_id ?? src.fuente}-${idx}`}
                        className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/70 px-3 py-1.5 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-200">{src.fuente}</p>
                          {src.doc_id && (
                            <p className="truncate font-mono text-[11px] text-slate-500">
                              {src.doc_id}
                            </p>
                          )}
                        </div>
                        <span className="ml-3 shrink-0 font-mono text-amber-300">
                          {src.score !== null && src.score !== undefined
                            ? src.score.toFixed(4)
                            : "—"}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Guardrails y errores
                </h3>
                <MetaRow
                  label="Guardrail activado"
                  value={record.guardrail_triggered ? "Sí" : "No"}
                />
                <MetaRow label="Tipo de fallo" value={record.failure_type || "No aplica"} />
                <MetaRow label="Capa" value={record.guardrail_layer || "No aplica"} />
                <MetaRow label="Motivo" value={record.guardrail_reason || "No aplica"} />
                <MetaRow label="Código de error" value={record.error_code || "No aplica"} />
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
