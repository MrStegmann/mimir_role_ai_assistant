import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, RefreshCw, ShieldAlert } from "lucide-react";
import { useMemo, useState } from "react";
import {
  exportTelemetryReport,
  fetchTelemetryDetail,
  fetchTelemetryList,
  fetchTelemetrySummary,
  type TelemetryExportFormat,
  type TelemetryExportMeta,
  type TelemetryFilterParams,
  type TelemetryTimeoutRisk,
} from "../api/telemetry";
import { TelemetryDetailDrawer } from "../components/TelemetryDetailDrawer";
import { TelemetryFiltersBar } from "../components/TelemetryFiltersBar";
import { TelemetrySummaryCards } from "../components/TelemetrySummaryCards";

const PAGE_SIZE = 25;

const EMPTY_FILTERS: TelemetryFilterParams = {
  from_date: undefined,
  to_date: undefined,
  source: "",
  decision: "",
  timeout_risk: "",
  guardrail_triggered: "",
  q: "",
};

function riskBadgeClass(risk: TelemetryTimeoutRisk): string {
  if (risk === "critical") return "bg-rose-500/20 text-rose-300 border-rose-500/30";
  if (risk === "warning") return "bg-amber-500/20 text-amber-300 border-amber-500/30";
  return "bg-emerald-500/15 text-emerald-300 border-emerald-500/25";
}

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("es-ES", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function TelemetryPage() {
  const [filters, setFilters] = useState<TelemetryFilterParams>(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [exportingFormat, setExportingFormat] = useState<TelemetryExportFormat | null>(null);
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

  const detailQuery = useQuery({
    queryKey: ["telemetry-detail", selectedId],
    queryFn: () => fetchTelemetryDetail(selectedId!),
    enabled: Boolean(selectedId),
  });

  const handleFiltersChange = (next: TelemetryFilterParams) => {
    setFilters(next);
    setPage(1);
    setExportError(null);
  };

  const handleReset = () => {
    setFilters(EMPTY_FILTERS);
    setPage(1);
    setExportError(null);
    setLastExportMeta(null);
  };

  const handleExport = async (format: TelemetryExportFormat) => {
    if (dateError) return;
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

  const handleRetry = () => {
    void summaryQuery.refetch();
    void listQuery.refetch();
  };

  const totalInteractions = summaryQuery.data?.total_interactions ?? 0;
  const items = listQuery.data?.items ?? [];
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
        onExport={(format) => void handleExport(format)}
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
          {lastExportMeta.limit}). Ajusta los filtros de fecha para descargar subconjuntos
          completos.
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

      <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/70">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-left text-xs">
            <thead className="border-b border-slate-800 bg-slate-900 text-[11px] uppercase tracking-wide text-slate-400">
              <tr>
                <th className="px-3 py-2.5">Fecha</th>
                <th className="px-3 py-2.5">Origen</th>
                <th className="px-3 py-2.5">Pregunta</th>
                <th className="px-3 py-2.5">Respuesta</th>
                <th className="px-3 py-2.5">Decisión</th>
                <th className="px-3 py-2.5 text-right">Latencia</th>
                <th className="px-3 py-2.5">Riesgo</th>
                <th className="px-3 py-2.5 text-center">Fuentes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {listQuery.isLoading && items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-400">
                    Cargando interacciones...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-400">
                    No hay registros de telemetría para los filtros actuales.
                  </td>
                </tr>
              ) : (
                items.map((item) => (
                  <tr
                    key={item.interaction_id}
                    onClick={() => setSelectedId(item.interaction_id)}
                    className="cursor-pointer transition hover:bg-slate-800/60"
                  >
                    <td className="whitespace-nowrap px-3 py-2.5 font-mono text-[11px] text-slate-300">
                      {formatDate(item.created_at)}
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                          item.source === "discord"
                            ? "border-indigo-500/30 bg-indigo-500/15 text-indigo-300"
                            : "border-sky-500/30 bg-sky-500/15 text-sky-300"
                        }`}
                      >
                        {item.source}
                      </span>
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
                  </tr>
                ))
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
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              aria-label="Página anterior"
              className="flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Anterior
            </button>
            <button
              type="button"
              disabled={totalPages === 0 || page >= totalPages || listQuery.isFetching}
              onClick={() => setPage((p) => p + 1)}
              aria-label="Página siguiente"
              className="flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Siguiente
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      {selectedId && (
        <TelemetryDetailDrawer
          record={detailQuery.data}
          isLoading={detailQuery.isLoading}
          error={
            detailQuery.isError
              ? detailQuery.error instanceof Error
                ? detailQuery.error.message
                : "No se pudo cargar el detalle."
              : null
          }
          onClose={() => setSelectedId(null)}
        />
      )}
    </div>
  );
}
