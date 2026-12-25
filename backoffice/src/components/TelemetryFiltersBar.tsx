import { Download, RotateCcw, Search } from "lucide-react";
import {
  ORIGIN_TO_RECORD_TYPE,
  TELEMETRY_ORIGINS,
  type TelemetryExportFormat,
  type TelemetryFilterParams,
  type TelemetryOrigin,
  type TelemetryRecordType,
  type TelemetrySource,
  type TelemetryTimeoutRisk,
} from "../api/telemetry";

interface TelemetryFiltersBarProps {
  filters: TelemetryFilterParams;
  dateError: string | null;
  totalInteractions: number;
  exportingFormat: TelemetryExportFormat | null;
  onChange: (next: TelemetryFilterParams) => void;
  onReset: () => void;
  onExport: (format: TelemetryExportFormat) => void;
}

const DECISIONS = [
  "llm_generated",
  "no_data_cutoff",
  "out_of_domain_cutoff",
  "llm_timeout_fallback",
  "system_busy",
  "temporary_unavailable",
  "greeting_llm",
  "sheet_action",
  "disambiguation_requested",
  "disambiguation_cancelled",
  "cancelled",
  "runtime_error",
];

function toInputDateTime(iso?: string): string {
  if (!iso) return "";
  return iso.slice(0, 16);
}

function fromInputDateTime(val: string): string | undefined {
  if (!val) return undefined;
  const parsed = new Date(val);
  if (Number.isNaN(parsed.getTime())) return undefined;
  return parsed.toISOString();
}

export function TelemetryFiltersBar({
  filters,
  dateError,
  totalInteractions,
  exportingFormat,
  onChange,
  onReset,
  onExport,
}: TelemetryFiltersBarProps) {
  const update = <K extends keyof TelemetryFilterParams>(
    key: K,
    value: TelemetryFilterParams[K]
  ) => {
    onChange({ ...filters, [key]: value });
  };

  const activeType = filters.record_type ?? "all";
  const availableOrigins =
    activeType === "all"
      ? TELEMETRY_ORIGINS
      : TELEMETRY_ORIGINS.filter((orig) => ORIGIN_TO_RECORD_TYPE[orig] === activeType);

  const handleTypeChange = (nextType: "all" | TelemetryRecordType) => {
    const nextOrigin =
      filters.origin &&
      nextType !== "all" &&
      ORIGIN_TO_RECORD_TYPE[filters.origin as TelemetryOrigin] !== nextType
        ? ""
        : filters.origin;
    onChange({ ...filters, record_type: nextType, origin: nextOrigin });
  };

  const exportDisabled = exportingFormat !== null || totalInteractions === 0 || Boolean(dateError);

  return (
    <div className="space-y-3 rounded-lg border border-slate-800 bg-slate-900/70 p-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="flex flex-col gap-1 text-xs text-slate-400">
          <span>Tipo</span>
          <select
            aria-label="Tipo"
            value={activeType}
            onChange={(e) => handleTypeChange(e.target.value as "all" | TelemetryRecordType)}
            className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
          >
            <option value="all">Todos</option>
            <option value="log">Logs</option>
            <option value="error">Errores</option>
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs text-slate-400">
          <span>Origen</span>
          <select
            aria-label="Origen"
            value={filters.origin ?? ""}
            onChange={(e) => update("origin", e.target.value as TelemetryOrigin | "")}
            className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
          >
            <option value="">Todos</option>
            {availableOrigins.map((orig) => (
              <option key={orig} value={orig}>
                {orig}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs text-slate-400">
          <span>Desde</span>
          <input
            type="datetime-local"
            aria-label="Desde"
            value={toInputDateTime(filters.from_date)}
            onChange={(e) => update("from_date", fromInputDateTime(e.target.value))}
            className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs text-slate-400">
          <span>Hasta</span>
          <input
            type="datetime-local"
            aria-label="Hasta"
            value={toInputDateTime(filters.to_date)}
            onChange={(e) => update("to_date", fromInputDateTime(e.target.value))}
            className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs text-slate-400">
          <span>Canal</span>
          <select
            aria-label="Canal"
            value={filters.source ?? ""}
            onChange={(e) => update("source", e.target.value as TelemetrySource | "")}
            className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
          >
            <option value="">Todos</option>
            <option value="discord">Discord</option>
            <option value="backoffice">Backoffice</option>
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs text-slate-400">
          <span>Decisión</span>
          <select
            aria-label="Decisión"
            value={filters.decision ?? ""}
            onChange={(e) => update("decision", e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
          >
            <option value="">Todas</option>
            {DECISIONS.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs text-slate-400">
          <span>Riesgo timeout</span>
          <select
            aria-label="Riesgo timeout"
            value={filters.timeout_risk ?? ""}
            onChange={(e) => update("timeout_risk", e.target.value as TelemetryTimeoutRisk | "")}
            className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
          >
            <option value="">Todos</option>
            <option value="ok">ok</option>
            <option value="warning">warning</option>
            <option value="critical">critical</option>
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs text-slate-400">
          <span>Guardrail</span>
          <select
            aria-label="Guardrail"
            value={
              filters.guardrail_triggered === "" || filters.guardrail_triggered === undefined
                ? ""
                : String(filters.guardrail_triggered)
            }
            onChange={(e) => {
              const v = e.target.value;
              update("guardrail_triggered", v === "" ? "" : v === "true");
            }}
            className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
          >
            <option value="">Todos</option>
            <option value="true">Activado</option>
            <option value="false">No activado</option>
          </select>
        </label>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
          <input
            type="search"
            aria-label="Buscar en pregunta o respuesta"
            placeholder="Buscar en pregunta o respuesta..."
            value={filters.q ?? ""}
            onChange={(e) => update("q", e.target.value)}
            className="w-full rounded-md border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-amber-400 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onReset}
            className="flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Limpiar filtros
          </button>

          <button
            type="button"
            disabled={exportDisabled}
            onClick={() => onExport("csv")}
            className="flex items-center gap-1.5 rounded-md border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-300 transition hover:bg-amber-500/25 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            {exportingFormat === "csv" ? "Exportando CSV..." : "Exportar CSV"}
          </button>

          <button
            type="button"
            disabled={exportDisabled}
            onClick={() => onExport("json")}
            className="flex items-center gap-1.5 rounded-md border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 text-xs font-medium text-sky-300 transition hover:bg-sky-500/25 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            {exportingFormat === "json" ? "Exportando JSON..." : "Exportar JSON"}
          </button>
        </div>
      </div>

      {dateError && (
        <p role="alert" className="text-xs font-medium text-rose-400">
          {dateError}
        </p>
      )}
    </div>
  );
}
