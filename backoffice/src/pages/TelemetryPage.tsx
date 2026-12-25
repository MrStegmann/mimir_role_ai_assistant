import { useQuery } from "@tanstack/react-query";
import {
  ChevronLeft,
  ChevronRight,
  FileJson,
  FileSpreadsheet,
  FileText,
  RefreshCw,
  ShieldAlert,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import {
  exportTelemetryReport,
  exportTelemetrySelection,
  exportTelemetrySingle,
  fetchTelemetryList,
  fetchTelemetrySummary,
  TELEMETRY_ORIGINS,
  type TelemetryExportFormat,
  type TelemetryExportMeta,
  type TelemetryFilterParams,
  type TelemetryOrigin,
  type TelemetryRecordType,
  type TelemetrySource,
  type TelemetryTimeoutRisk,
} from "../api/telemetry";
import { TelemetryFiltersBar } from "../components/TelemetryFiltersBar";
import { TelemetrySummaryCards } from "../components/TelemetrySummaryCards";

const PAGE_SIZE = 25;

function parseFiltersFromSearchParams(params: URLSearchParams): TelemetryFilterParams {
  const recordTypeRaw = params.get("record_type");
  const record_type: "all" | TelemetryRecordType =
    recordTypeRaw === "log" || recordTypeRaw === "error" ? recordTypeRaw : "all";
  const originRaw = params.get("origin");
  const origin: TelemetryOrigin | "" =
    originRaw && TELEMETRY_ORIGINS.includes(originRaw as TelemetryOrigin)
      ? (originRaw as TelemetryOrigin)
      : "";
  const source = params.get("source");
  const timeoutRisk = params.get("timeout_risk");
  const guardrailRaw = params.get("guardrail_triggered");
  let guardrail_triggered: boolean | "" = "";
  if (guardrailRaw === "true") guardrail_triggered = true;
  else if (guardrailRaw === "false") guardrail_triggered = false;

  return {
    from_date: params.get("from_date") || undefined,
    to_date: params.get("to_date") || undefined,
    record_type,
    origin,
    source: source === "discord" || source === "backoffice" ? (source as TelemetrySource) : "",
    decision: params.get("decision") || "",
    timeout_risk:
      timeoutRisk === "ok" || timeoutRisk === "warning" || timeoutRisk === "critical"
        ? (timeoutRisk as TelemetryTimeoutRisk)
        : "",
    guardrail_triggered,
    q: params.get("q") || "",
  };
}

function parsePageFromSearchParams(params: URLSearchParams): number {
  const raw = Number(params.get("page") || "1");
  return Number.isInteger(raw) && raw >= 1 ? raw : 1;
}

function writeStateToSearchParams(filters: TelemetryFilterParams, page: number): URLSearchParams {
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
  if (page > 1) params.set("page", String(page));
  return params;
}

function riskBadgeClass(risk: TelemetryTimeoutRisk): string {
  if (risk === "critical") return "bg-rose-500/20 text-rose-300 border-rose-500/30";
  if (risk === "warning") return "bg-amber-500/20 text-amber-300 border-amber-500/30";
  return "bg-emerald-500/15 text-emerald-300 border-emerald-500/25";
}

function formatDate(iso: string): string {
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

export function TelemetryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();

  const filters = useMemo(() => parseFiltersFromSearchParams(searchParams), [searchParams]);
  const page = useMemo(() => parsePageFromSearchParams(searchParams), [searchParams]);

  const [selectedIds, setSelectedIds] = useState<Set<string>>(() => new Set());
  const [exportingFormat, setExportingFormat] = useState<TelemetryExportFormat | null>(null);
  const [selectionExportingFormat, setSelectionExportingFormat] =
    useState<TelemetryExportFormat | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [lastExportMeta, setLastExportMeta] = useState<TelemetryExportMeta | null>(null);

  const dateError = useMemo(() => {
    if (!filters.from_date || !filters.to_date) return null;
    if (new Date(filters.from_date).getTime() > new Date(filters.to_date).getTime()) {
      return "La fecha inicial (Desde) no puede ser posterior a la fecha final (Hasta).";
    }
    return null;
  }, [filters.from_date, filters.to_date]);

  const queryEnabled = !dateError;

  const summaryQuery = useQuery({
    queryKey: ["telemetry-summary", filters],
    queryFn: () => fetchTelemetrySummary(filters),
    enabled: queryEnabled,
  });

  const listQuery = useQuery({
    queryKey: ["telemetry-list", filters, page],
    queryFn: () => fetchTelemetryList(filters, page, PAGE_SIZE),
    enabled: queryEnabled,
  });

  const handleFiltersChange = (next: TelemetryFilterParams) => {
    setSearchParams(writeStateToSearchParams(next, 1));
    setSelectedIds(new Set());
    setExportError(null);
  };

  const handleReset = () => {
    setSearchParams(new URLSearchParams());
    setSelectedIds(new Set());
    setExportError(null);
    setLastExportMeta(null);
  };

  const handlePageChange = (nextPage: number) => {
    const safePage = Math.max(1, nextPage);
    setSearchParams(writeStateToSearchParams(filters, safePage));
  };

  const handleRowOpen = (interactionId: string) => {
    navigate(`/telemetry/${encodeURIComponent(interactionId)}`, {
      state: { fromSearch: location.search },
    });
  };

  const toggleRowSelection = (interactionId: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(interactionId)) {
        next.delete(interactionId);
      } else {
        next.add(interactionId);
      }
      return next;
    });
  };

  const items = listQuery.data?.items ?? [];
  const allCurrentPageSelected =
    items.length > 0 && items.every((item) => selectedIds.has(item.interaction_id));
  const someCurrentPageSelected =
    items.some((item) => selectedIds.has(item.interaction_id)) && !allCurrentPageSelected;

  const toggleCurrentPageSelection = () => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (allCurrentPageSelected) {
        for (const item of items) {
          next.delete(item.interaction_id);
        }
      } else {
        for (const item of items) {
          next.add(item.interaction_id);
        }
      }
      return next;
    });
  };

  const handleExportFiltered = async (format: TelemetryExportFormat) => {
    if (dateError || format === "md") return;
    if ((summaryQuery.data?.total_interactions ?? 0) === 0) {
      setExportError("No hay registros de telemetría para exportar con los filtros seleccionados.");
      return;
    }

    setExportError(null);
    setLastExportMeta(null);
    setExportingFormat(format);
    try {
      const meta = await exportTelemetryReport(format, filters);
      setLastExportMeta(meta);
    } catch (err) {
      setExportError(
        err instanceof Error ? err.message : "No se pudo generar el informe de telemetría."
      );
    } finally {
      setExportingFormat(null);
    }
  };

  const handleExportSelection = async (format: TelemetryExportFormat) => {
    if (selectedIds.size === 0) return;
    setExportError(null);
    setLastExportMeta(null);
    setSelectionExportingFormat(format);
    try {
      const meta = await exportTelemetrySelection(format, Array.from(selectedIds));
      setLastExportMeta(meta);
    } catch (err) {
      setExportError(
        err instanceof Error ? err.message : "No se pudo exportar la selección de telemetría."
      );
    } finally {
      setSelectionExportingFormat(null);
    }
  };

  const handleQuickSingleExport = async (
    interactionId: string,
    format: Exclude<TelemetryExportFormat, "md">
  ) => {
    setExportError(null);
    try {
      const meta = await exportTelemetrySingle(interactionId, format);
      setLastExportMeta(meta);
    } catch (err) {
      setExportError(
        err instanceof Error ? err.message : "No se pudo descargar el registro seleccionado."
      );
    }
  };

  const handleRetry = () => {
    void summaryQuery.refetch();
    void listQuery.refetch();
  };

  const totalInteractions = summaryQuery.data?.total_interactions ?? 0;
  const totalPages = listQuery.data?.total_pages ?? 0;
  const hasLoadError = summaryQuery.isError || listQuery.isError;
  const loadErrorMessage =
    (summaryQuery.error instanceof Error && summaryQuery.error.message) ||
    (listQuery.error instanceof Error && listQuery.error.message) ||
    "Error al cargar los datos de telemetría.";

  return (
    <div className="mx-auto max-w-7xl space-y-5 px-4 py-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Telemetría LLM</h1>
          <p className="text-xs text-slate-400">
            Registro automático de preguntas, respuestas, latencias, fuentes y guardrails en
            producción.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRetry}
          className="flex w-fit items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Actualizar
        </button>
      </div>

      <TelemetryFiltersBar
        filters={filters}
        dateError={dateError}
        totalInteractions={totalInteractions}
        exportingFormat={exportingFormat}
        onChange={handleFiltersChange}
        onReset={handleReset}
        onExport={(format) => void handleExportFiltered(format)}
      />

      {exportError && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300"
        >
          {exportError}
        </div>
      )}

      {lastExportMeta?.truncated && (
        <div
          role="status"
          className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200"
        >
          El informe <strong>{lastExportMeta.filename}</strong> se truncó a{" "}
          <strong>{lastExportMeta.exportedCount}</strong> registros de{" "}
          <strong>{lastExportMeta.totalMatching}</strong> coincidentes (límite{" "}
          {lastExportMeta.limit}). Ajusta la selección o los filtros de fecha para descargar
          subconjuntos completos.
        </div>
      )}

      {hasLoadError && (
        <div
          role="alert"
          className="flex items-center justify-between gap-4 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300"
        >
          <span>{loadErrorMessage}</span>
          <button
            type="button"
            onClick={handleRetry}
            className="shrink-0 rounded-md border border-rose-400/50 bg-rose-500/20 px-3 py-1 text-xs font-medium text-rose-100 hover:bg-rose-500/30"
          >
            Reintentar
          </button>
        </div>
      )}

      <TelemetrySummaryCards summary={summaryQuery.data} isLoading={summaryQuery.isLoading} />

      {selectedIds.size > 0 && (
        <div
          role="region"
          aria-label="Acciones para registros seleccionados"
          className="flex flex-col gap-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-center gap-3 text-xs text-amber-100">
            <span>
              <strong>{selectedIds.size}</strong>{" "}
              {selectedIds.size === 1 ? "registro seleccionado" : "registros seleccionados"}
            </span>
            <button
              type="button"
              onClick={() => setSelectedIds(new Set())}
              className="inline-flex items-center gap-1 rounded border border-amber-400/40 px-2 py-0.5 text-[11px] text-amber-200 hover:bg-amber-500/20"
            >
              <X className="h-3 w-3" />
              Limpiar selección
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={selectionExportingFormat !== null}
              onClick={() => void handleExportSelection("csv")}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
            >
              <FileSpreadsheet className="h-3.5 w-3.5" />
              {selectionExportingFormat === "csv" ? "Exportando..." : "Exportar logs CSV"}
            </button>
            <button
              type="button"
              disabled={selectionExportingFormat !== null}
              onClick={() => void handleExportSelection("json")}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
            >
              <FileJson className="h-3.5 w-3.5" />
              {selectionExportingFormat === "json" ? "Exportando..." : "Exportar logs JSON"}
            </button>
            <button
              type="button"
              disabled={selectionExportingFormat !== null}
              onClick={() => void handleExportSelection("md")}
              className="inline-flex items-center gap-1.5 rounded-md border border-amber-400/60 bg-amber-500/20 px-3 py-1.5 text-xs font-medium text-amber-100 transition hover:bg-amber-500/30 disabled:opacity-50"
            >
              <FileText className="h-3.5 w-3.5" />
              {selectionExportingFormat === "md"
                ? "Generando..."
                : "Generar reporte profesional (.md)"}
            </button>
          </div>
        </div>
      )}

      <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/70">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] text-left text-xs">
            <thead className="border-b border-slate-800 bg-slate-900 text-[11px] uppercase tracking-wide text-slate-400">
              <tr>
                <th className="w-10 px-3 py-2.5 text-center">
                  <input
                    type="checkbox"
                    aria-label="Seleccionar página actual"
                    checked={allCurrentPageSelected}
                    ref={(el) => {
                      if (el) el.indeterminate = someCurrentPageSelected;
                    }}
                    disabled={items.length === 0}
                    onChange={toggleCurrentPageSelection}
                    className="h-3.5 w-3.5 cursor-pointer rounded border-slate-600 bg-slate-800 accent-amber-500"
                  />
                </th>
                <th className="px-3 py-2.5">Fecha</th>
                <th className="px-3 py-2.5">Tipo / Origen</th>
                <th className="px-3 py-2.5">Canal</th>
                <th className="px-3 py-2.5">Pregunta</th>
                <th className="px-3 py-2.5">Respuesta</th>
                <th className="px-3 py-2.5">Decisión</th>
                <th className="px-3 py-2.5 text-right">Latencia</th>
                <th className="px-3 py-2.5">Riesgo</th>
                <th className="px-3 py-2.5 text-center">Fuentes</th>
                <th className="px-3 py-2.5 text-center">Exportar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {listQuery.isLoading && items.length === 0 ? (
                <tr>
                  <td colSpan={11} className="px-4 py-10 text-center text-slate-400">
                    Cargando interacciones...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={11} className="px-4 py-10 text-center text-slate-400">
                    No hay registros de telemetría para los filtros actuales.
                  </td>
                </tr>
              ) : (
                items.map((item) => {
                  const isSelected = selectedIds.has(item.interaction_id);
                  return (
                    <tr
                      key={item.interaction_id}
                      onClick={() => handleRowOpen(item.interaction_id)}
                      className={`cursor-pointer transition hover:bg-slate-800/60 ${
                        isSelected ? "bg-amber-500/10" : ""
                      }`}
                    >
                      <td
                        className="px-3 py-2.5 text-center"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <input
                          type="checkbox"
                          aria-label={`Seleccionar interacción ${item.interaction_id}`}
                          checked={isSelected}
                          onChange={() => toggleRowSelection(item.interaction_id)}
                          className="h-3.5 w-3.5 cursor-pointer rounded border-slate-600 bg-slate-800 accent-amber-500"
                        />
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono text-[11px] text-slate-300">
                        {formatDate(item.created_at)}
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="flex flex-col items-start gap-1">
                          <span
                            className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                              item.record_type === "error"
                                ? "border-rose-500/40 bg-rose-500/15 text-rose-300"
                                : "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                            }`}
                          >
                            {item.record_type}
                          </span>
                          <span className="font-mono text-[10px] text-slate-300">
                            {item.origin}
                          </span>
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        {item.source ? (
                          <span
                            className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                              item.source === "discord"
                                ? "border-indigo-500/30 bg-indigo-500/15 text-indigo-300"
                                : "border-sky-500/30 bg-sky-500/15 text-sky-300"
                            }`}
                          >
                            {item.source}
                          </span>
                        ) : (
                          <span className="text-[10px] italic text-slate-500">No aplica</span>
                        )}
                      </td>
                      <td className="max-w-[220px] truncate px-3 py-2.5 text-slate-100">
                        {item.query_preview}
                      </td>
                      <td className="max-w-[220px] truncate px-3 py-2.5 text-slate-300">
                        {item.response_preview || <span className="italic text-slate-500">—</span>}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5">
                        <div className="flex items-center gap-1.5">
                          <span className="font-mono text-[11px] text-slate-200">
                            {item.decision}
                          </span>
                          {item.guardrail_triggered && (
                            <span title="Guardrail activado">
                              <ShieldAlert className="h-3.5 w-3.5 text-amber-300" />
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono text-slate-300">
                        {item.latency_ms !== null && item.latency_ms !== undefined
                          ? `${Math.round(item.latency_ms)} ms`
                          : "—"}
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${riskBadgeClass(
                            item.timeout_risk
                          )}`}
                        >
                          {item.timeout_risk}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-center font-mono text-slate-300">
                        {item.retrieved_count}
                      </td>
                      <td
                        className="px-3 py-2.5 text-center"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            title="Descargar JSON de esta interacción"
                            aria-label={`Descargar JSON de ${item.interaction_id}`}
                            onClick={() => void handleQuickSingleExport(item.interaction_id, "json")}
                            className="rounded border border-slate-700 bg-slate-800 p-1 text-slate-300 hover:bg-slate-700 hover:text-slate-100"
                          >
                            <FileJson className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            title="Descargar CSV de esta interacción"
                            aria-label={`Descargar CSV de ${item.interaction_id}`}
                            onClick={() => void handleQuickSingleExport(item.interaction_id, "csv")}
                            className="rounded border border-slate-700 bg-slate-800 p-1 text-slate-300 hover:bg-slate-700 hover:text-slate-100"
                          >
                            <FileSpreadsheet className="h-3 w-3" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-slate-800 px-4 py-2.5 text-xs text-slate-400">
          <span>
            Página <strong>{totalPages === 0 ? 0 : page}</strong> de <strong>{totalPages}</strong>{" "}
            ({listQuery.data?.total ?? 0} registros)
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={page <= 1 || listQuery.isFetching}
              onClick={() => handlePageChange(page - 1)}
              aria-label="Página anterior"
              className="flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Anterior
            </button>
            <button
              type="button"
              disabled={totalPages === 0 || page >= totalPages || listQuery.isFetching}
              onClick={() => handlePageChange(page + 1)}
              aria-label="Página siguiente"
              className="flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Siguiente
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
