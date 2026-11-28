import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import { AlertTriangle, ChevronDown, ChevronRight, Clock, Send, ShieldAlert, Sparkles } from "lucide-react";
import {
  AdminChatMessage,
  ChatDebugMetadata,
  TimeoutRiskLevel,
  createSession,
  deleteSession,
  listMessages,
  listSessions,
  renameSession,
  sendChatMessage,
} from "../api/chat";
import { ChatSidebar } from "../components/ChatSidebar";

const DEFAULT_GENERATION_BUDGET_MS = 90_000;
const DEFAULT_QUEUE_BUDGET_MS = 60_000;
const WARNING_THRESHOLD_RATIO = 0.7;
const CRITICAL_THRESHOLD_RATIO = 0.85;

export function resolveTimeoutTelemetry(debug: ChatDebugMetadata): {
  genBudgetMs: number;
  queueBudgetMs: number;
  genRatio: number | null;
  queueRatio: number | null;
  risk: TimeoutRiskLevel;
} {
  const genBudgetMs =
    debug.generation_timeout_budget_ms && debug.generation_timeout_budget_ms > 0
      ? debug.generation_timeout_budget_ms
      : DEFAULT_GENERATION_BUDGET_MS;
  const queueBudgetMs =
    debug.queue_timeout_budget_ms && debug.queue_timeout_budget_ms > 0
      ? debug.queue_timeout_budget_ms
      : DEFAULT_QUEUE_BUDGET_MS;

  const effectiveGenMs =
    debug.generation_ms !== null && debug.generation_ms !== undefined
      ? debug.generation_ms
      : debug.llm_invoked && debug.latency_ms !== null && debug.latency_ms !== undefined
        ? Math.max(0, debug.latency_ms - (debug.queue_wait_ms ?? 0))
        : null;

  const genRatio =
    debug.generation_timeout_ratio !== null && debug.generation_timeout_ratio !== undefined
      ? debug.generation_timeout_ratio
      : effectiveGenMs !== null
        ? effectiveGenMs / genBudgetMs
        : null;

  const queueRatio =
    debug.queue_timeout_ratio !== null && debug.queue_timeout_ratio !== undefined
      ? debug.queue_timeout_ratio
      : debug.queue_wait_ms !== null && debug.queue_wait_ms !== undefined
        ? debug.queue_wait_ms / queueBudgetMs
        : null;

  if (debug.timeout_risk) {
    return { genBudgetMs, queueBudgetMs, genRatio, queueRatio, risk: debug.timeout_risk };
  }

  const maxRatio = Math.max(genRatio ?? 0, queueRatio ?? 0);
  const isTimeoutDecision =
    debug.decision === "llm_timeout_fallback" || debug.decision === "system_busy";

  let risk: TimeoutRiskLevel = "ok";
  if (isTimeoutDecision || maxRatio >= CRITICAL_THRESHOLD_RATIO) {
    risk = "critical";
  } else if (maxRatio >= WARNING_THRESHOLD_RATIO) {
    risk = "warning";
  }

  return { genBudgetMs, queueBudgetMs, genRatio, queueRatio, risk };
}

function formatMs(ms?: number | null): string {
  if (ms === null || ms === undefined) return "N/A";
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(2)} s (${Math.round(ms)} ms)`;
  }
  return `${ms.toFixed(1)} ms`;
}

function MessageDebugPanel({ message }: { message: AdminChatMessage }) {
  const [expanded, setExpanded] = useState(false);
  const debug = message.debug;
  if (!debug) return null;

  const { genBudgetMs, queueBudgetMs, genRatio, queueRatio, risk } = resolveTimeoutTelemetry(debug);
  const guardrailActive =
    debug.guardrail_triggered ??
    (debug.decision === "no_data_cutoff" || debug.decision === "out_of_domain_cutoff");
  const scoresList =
    debug.retrieval_scores && debug.retrieval_scores.length > 0
      ? debug.retrieval_scores
      : debug.retrieved_chunks.map((c) => c.score);

  const riskBadgeClass =
    risk === "critical"
      ? "border-red-500/50 bg-red-950/70 text-red-300"
      : risk === "warning"
        ? "border-amber-500/50 bg-amber-950/70 text-amber-300"
        : "border-emerald-500/40 bg-emerald-950/50 text-emerald-300";

  const riskLabel =
    risk === "critical"
      ? "Riesgo crítico de timeout"
      : risk === "warning"
        ? "Acercándose a límite de timeout"
        : "Presupuesto de latencia OK";

  return (
    <div className="mt-3 border-t border-slate-700/60 pt-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          className="flex items-center gap-1.5 text-xs font-medium text-amber-300 hover:text-amber-200"
        >
          {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          Fuentes y observabilidad ({debug.retrieved_chunks.length} fragmentos)
        </button>

        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          {debug.latency_ms !== null && debug.latency_ms !== undefined && (
            <span className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-950 px-2 py-0.5 text-slate-300">
              <Clock className="h-3 w-3 text-amber-400" />
              {formatMs(debug.latency_ms)}
            </span>
          )}
          <span className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-medium ${riskBadgeClass}`}>
            {risk !== "ok" && <AlertTriangle className="h-3 w-3" />}
            {riskLabel}
          </span>
        </div>
      </div>

      {expanded && (
        <div className="mt-2 space-y-2.5 rounded-lg border border-slate-800 bg-slate-950/80 p-3 text-xs text-slate-300">
          {risk !== "ok" && (
            <div
              role="alert"
              className={`flex items-start gap-2 rounded-md border p-2.5 text-xs ${
                risk === "critical"
                  ? "border-red-500/60 bg-red-950/60 text-red-200"
                  : "border-amber-500/60 bg-amber-950/60 text-amber-200"
              }`}
            >
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <p className="font-semibold">
                  {risk === "critical"
                    ? "Alerta: Latencia crítica o corte por timeout detectado"
                    : "Aviso: La consulta consume más del 70% del presupuesto de timeout"}
                </p>
                <p className="mt-0.5 text-[11px] opacity-90">
                  Revisa si un aumento en <code>LLM_MAX_NEW_TOKENS</code>, <code>RAG_TOP_K</code> o{" "}
                  <code>RAG_CONTEXT_MAX_CHARS</code> está acercando peligrosamente el turno a{" "}
                  <code>LLM_GENERATION_TIMEOUT_SECONDS</code> ({(genBudgetMs / 1000).toFixed(1)} s) o{" "}
                  <code>INFERENCE_QUEUE_TIMEOUT_SECONDS</code> ({(queueBudgetMs / 1000).toFixed(1)} s).
                </p>
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-3">
            <span>
              <strong>Intent:</strong> {debug.intent}
            </span>
            <span>
              <strong>Decisión:</strong> {debug.decision}
            </span>
            <span>
              <strong>Guardrail activado:</strong> {guardrailActive ? "Sí (corte)" : "No"}
            </span>
            <span>
              <strong>LLM invocado:</strong> {debug.llm_invoked ? "Sí" : "No (corte determinista)"}
            </span>
            <span>
              <strong>Max score:</strong>{" "}
              {debug.max_score !== null && debug.max_score !== undefined
                ? debug.max_score.toFixed(4)
                : "N/A"}
            </span>
          </div>

          <div className="grid grid-cols-1 gap-2 rounded border border-slate-800/90 bg-slate-900/70 p-2.5 sm:grid-cols-3">
            <div>
              <span className="text-[11px] text-slate-400">Latencia total (latency_ms)</span>
              <p className="font-mono text-xs font-semibold text-slate-100">
                {formatMs(debug.latency_ms)}
              </p>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">
                Espera en cola (queue_wait_ms / {(queueBudgetMs / 1000).toFixed(0)}s)
              </span>
              <p className="font-mono text-xs font-semibold text-slate-100">
                {formatMs(debug.queue_wait_ms)}
                {queueRatio !== null && (
                  <span className="ml-1.5 text-[11px] text-amber-300">
                    ({(queueRatio * 100).toFixed(1)}%)
                  </span>
                )}
              </p>
            </div>
            <div>
              <span className="text-[11px] text-slate-400">
                Generación LLM (generation_ms / {(genBudgetMs / 1000).toFixed(0)}s)
              </span>
              <p className="font-mono text-xs font-semibold text-slate-100">
                {formatMs(debug.generation_ms)}
                {genRatio !== null && (
                  <span className="ml-1.5 text-[11px] text-amber-300">
                    ({(genRatio * 100).toFixed(1)}%)
                  </span>
                )}
              </p>
            </div>
          </div>

          {scoresList.length > 0 && (
            <div>
              <strong>Scores RRF (retrieval_scores):</strong>{" "}
              <span className="font-mono text-[11px] text-amber-300">
                [{scoresList.map((s) => s.toFixed(4)).join(", ")}]
              </span>
            </div>
          )}

          {debug.sources.length > 0 && (
            <div>
              <strong>Fuentes:</strong> {debug.sources.join(", ")}
            </div>
          )}

          {debug.retrieved_chunks.length > 0 && (
            <div className="space-y-1.5">
              <strong>Fragmentos recuperados:</strong>
              {debug.retrieved_chunks.map((chunk) => (
                <div
                  key={chunk.chunk_id}
                  className="rounded border border-slate-800 bg-slate-900 p-2"
                >
                  <div className="flex items-center justify-between text-[11px] text-amber-300">
                    <span>{chunk.fuente}</span>
                    <span>score: {chunk.score.toFixed(4)}</span>
                  </div>
                  <p className="mt-1 whitespace-pre-wrap text-[11px] text-slate-300">{chunk.text}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function ChatPage() {
  const queryClient = useQueryClient();
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [queryInput, setQueryInput] = useState("");
  const [chatError, setChatError] = useState<string | null>(null);

  const { data: sessions = [] } = useQuery({
    queryKey: ["admin-sessions"],
    queryFn: listSessions,
  });

  useEffect(() => {
    if (!activeSessionId && sessions.length > 0) {
      setActiveSessionId(sessions[0].session_id);
    }
  }, [activeSessionId, sessions]);

  const { data: messages = [], isLoading: messagesLoading } = useQuery({
    queryKey: ["admin-session-messages", activeSessionId],
    queryFn: () => listMessages(activeSessionId!),
    enabled: Boolean(activeSessionId),
  });

  const createMutation = useMutation({
    mutationFn: () => createSession(),
    onSuccess: (created) => {
      setActiveSessionId(created.session_id);
      void queryClient.invalidateQueries({ queryKey: ["admin-sessions"] });
    },
  });

  const sendMutation = useMutation({
    mutationFn: async (text: string) => {
      let targetSessionId = activeSessionId;
      if (!targetSessionId) {
        const created = await createSession();
        targetSessionId = created.session_id;
        setActiveSessionId(targetSessionId);
      }
      return sendChatMessage(targetSessionId, text);
    },
    onSuccess: (res) => {
      setChatError(null);
      setQueryInput("");
      void queryClient.invalidateQueries({ queryKey: ["admin-sessions"] });
      void queryClient.invalidateQueries({
        queryKey: ["admin-session-messages", res.session.session_id],
      });
    },
    onError: (err) => {
      setChatError(err instanceof Error ? err.message : "Error al enviar la consulta.");
    },
  });

  const handleRename = async (sessionId: string, newTitle: string) => {
    await renameSession(sessionId, newTitle);
    await queryClient.invalidateQueries({ queryKey: ["admin-sessions"] });
  };

  const handleDelete = async (sessionId: string) => {
    await deleteSession(sessionId);
    if (activeSessionId === sessionId) {
      setActiveSessionId(null);
    }
    await queryClient.invalidateQueries({ queryKey: ["admin-sessions"] });
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const trimmed = queryInput.trim();
    if (!trimmed || sendMutation.isPending) return;
    sendMutation.mutate(trimmed);
  };

  return (
    <div className="flex h-[calc(100vh-3.5rem)] overflow-hidden">
      <ChatSidebar
        sessions={sessions}
        activeSessionId={activeSessionId}
        isCreating={createMutation.isPending}
        onSelectSession={setActiveSessionId}
        onCreateSession={() => createMutation.mutate()}
        onRenameSession={handleRename}
        onDeleteSession={handleDelete}
      />

      <section className="flex flex-1 flex-col bg-slate-950">
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {!activeSessionId ? (
            <div className="flex h-full flex-col items-center justify-center text-center text-slate-400">
              <Sparkles className="mb-3 h-8 w-8 text-amber-400" />
              <p className="text-sm font-medium text-slate-200">
                Chat de pruebas del agente DMAI
              </p>
              <p className="mt-1 max-w-md text-xs text-slate-400">
                Crea una nueva sesión o envía una consulta directamente para probar la recuperación
                en Qdrant y los guardrails de cero invención.
              </p>
            </div>
          ) : messagesLoading ? (
            <p className="text-center text-xs text-slate-400">Cargando mensajes...</p>
          ) : messages.length === 0 ? (
            <p className="text-center text-xs text-slate-500">
              Sesión lista. Escribe una pregunta sobre el manual para probar el motor RAG.
            </p>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.message_id}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-3xl rounded-2xl px-4 py-3 text-sm ${
                    msg.role === "user"
                      ? "bg-amber-500 text-slate-950 font-medium"
                      : "border border-slate-800 bg-slate-900 text-slate-100"
                  }`}
                >
                  {msg.role === "assistant" ? (
                    <div className="prose prose-invert prose-sm max-w-none">
                      <ReactMarkdown>{msg.content}</ReactMarkdown>
                    </div>
                  ) : (
                    <p className="whitespace-pre-wrap">{msg.content}</p>
                  )}
                  {msg.role === "assistant" && <MessageDebugPanel message={msg} />}
                </div>
              </div>
            ))
          )}
        </div>

        <form
          onSubmit={handleSubmit}
          className="border-t border-slate-800 bg-slate-900/80 p-4"
        >
          {chatError && <p className="mb-2 text-xs text-red-400">{chatError}</p>}
          <div className="mx-auto flex max-w-4xl items-center gap-3">
            <input
              type="text"
              value={queryInput}
              onChange={(e) => setQueryInput(e.target.value)}
              placeholder="Escribe una consulta de prueba sobre el manual..."
              className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:border-amber-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={sendMutation.isPending || !queryInput.trim()}
              className="flex items-center gap-2 rounded-xl bg-amber-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-amber-400 disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              {sendMutation.isPending ? "Consultando..." : "Enviar"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
