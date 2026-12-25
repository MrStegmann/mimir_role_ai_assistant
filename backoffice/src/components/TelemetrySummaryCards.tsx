import { Activity, AlertTriangle, Clock, ShieldAlert } from "lucide-react";
import type { TelemetrySummary } from "../api/telemetry";

interface TelemetrySummaryCardsProps {
  summary?: TelemetrySummary;
  isLoading: boolean;
}

function formatMs(value?: number | null): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${Math.round(value)} ms`;
}

function DistributionBars({
  title,
  counts,
  total,
  barClass,
}: {
  title: string;
  counts: Record<string, number>;
  total: number;
  barClass: string;
}) {
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
      <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-400">{title}</h3>
      {entries.length === 0 ? (
        <p className="text-xs text-slate-500">Sin datos en el rango actual.</p>
      ) : (
        <div className="space-y-2">
          {entries.map(([key, count]) => {
            const pct = total > 0 ? Math.round((count / total) * 100) : 0;
            return (
              <div key={key} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="truncate font-mono text-slate-300">{key}</span>
                  <span className="ml-2 shrink-0 text-slate-400">
                    {count} ({pct}%)
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className={`h-full rounded-full ${barClass}`}
                    style={{ width: `${Math.min(100, pct)}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function TelemetrySummaryCards({ summary, isLoading }: TelemetrySummaryCardsProps) {
  if (isLoading && !summary) {
    return (
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5" aria-busy="true">
        {Array.from({ length: 5 }).map((_, idx) => (
          <div
            key={idx}
            className="h-24 animate-pulse rounded-lg border border-slate-800 bg-slate-900/60"
          />
        ))}
      </div>
    );
  }

  const total = summary?.total_interactions ?? 0;
  const logCount = summary?.log_count ?? 0;
  const errorCount = summary?.error_count ?? 0;
  const warnings = summary?.timeout_risk_counts?.warning ?? 0;
  const criticals = summary?.timeout_risk_counts?.critical ?? 0;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total registros</span>
            <Activity className="h-4 w-4 text-amber-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-100" data-testid="kpi-total">
            {total}
          </p>
          <p className="mt-0.5 text-xs text-slate-400" data-testid="kpi-logs-vs-errors">
            <span className="text-sky-300">{logCount} logs</span> ·{" "}
            <span className="text-rose-300">{errorCount} errores</span>
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Latencia media</span>
            <Clock className="h-4 w-4 text-sky-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-100" data-testid="kpi-avg-latency">
            {formatMs(summary?.avg_latency_ms)}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Latencia p95</span>
            <Clock className="h-4 w-4 text-indigo-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-100" data-testid="kpi-p95-latency">
            {formatMs(summary?.p95_latency_ms)}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Tasa incidencias</span>
            <AlertTriangle className="h-4 w-4 text-rose-400" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-100" data-testid="kpi-error-rate">
            {summary ? `${summary.error_fallback_rate.toFixed(1)}%` : "—"}
          </p>
          <p className="mt-0.5 text-xs text-slate-500">
            {summary?.error_fallback_count ?? 0} fallback/error
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Guardrails / Timeout</span>
            <ShieldAlert className="h-4 w-4 text-amber-300" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-100" data-testid="kpi-guardrails">
            {summary?.guardrail_triggered_count ?? 0}
          </p>
          <p className="mt-0.5 text-xs text-slate-500">
            <span className="text-amber-300">{warnings} warn</span> ·{" "}
            <span className="text-rose-400">{criticals} crit</span>
          </p>
        </div>
      </div>

      {summary && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <DistributionBars
            title="Distribución por decisión"
            counts={summary.decision_counts}
            total={total}
            barClass="bg-amber-400/80"
          />
          <DistributionBars
            title="Distribución por origen (origin)"
            counts={summary.origin_counts ?? {}}
            total={total}
            barClass="bg-rose-400/80"
          />
          <DistributionBars
            title="Distribución por canal"
            counts={summary.source_counts}
            total={total}
            barClass="bg-sky-400/80"
          />
        </div>
      )}
    </div>
  );
}
