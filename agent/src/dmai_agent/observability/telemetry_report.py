"""Deterministic Markdown (.md) professional report renderer for LLM telemetry."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from dmai_agent.api.schemas import TelemetryExportScope, TelemetryRecord, TelemetrySummary

_BACKTICK_RUN_RE = re.compile(r"`+")

_SCOPE_LABELS: dict[str, str] = {
    "individual": "Individual (1 interacción)",
    "selection": "Selección manual",
    "filtered": "Filtros activos",
}


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_utc(dt: datetime) -> str:
    return _ensure_utc(dt).strftime("%Y-%m-%d %H:%M:%S UTC")


def _format_ms(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.2f} ms"


def _format_ratio(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f}%"


def _escape_table_cell(value: object) -> str:
    """Escape pipes and newlines so user/system values cannot break Markdown tables."""
    if value is None:
        return "—"
    text = str(value)
    if not text:
        return "—"
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("|", "\\|")
    text = text.replace("\n", " ")
    return text


def _code_fence(text: str, lang: str = "text") -> str:
    """Wrap text in a Markdown fenced code block safe against internal backtick sequences."""
    runs = [len(match.group(0)) for match in _BACKTICK_RUN_RE.finditer(text)]
    fence_len = max(3, (max(runs) + 1) if runs else 3)
    fence = "`" * fence_len
    return f"{fence}{lang}\n{text}\n{fence}"


def _render_distribution_table(header_label: str, counts: dict[str, int], total: int) -> list[str]:
    lines = [
        f"| {header_label} | Cantidad | Porcentaje |",
        "| --- | ---: | ---: |",
    ]
    if not counts:
        lines.append("| — | 0 | 0.0% |")
        return lines
    for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        pct = (count / total * 100.0) if total > 0 else 0.0
        lines.append(f"| {_escape_table_cell(key)} | {count} | {pct:.1f}% |")
    return lines


def render_telemetry_markdown_report(
    records: list[TelemetryRecord],
    summary: TelemetrySummary,
    *,
    scope: TelemetryExportScope = "selection",
    generated_at: datetime | None = None,
    total_matching: int | None = None,
    limit_applied: int | None = None,
    truncated: bool = False,
) -> str:
    """Render a deterministic, audit-grade Markdown (.md) telemetry report."""
    now_utc = _ensure_utc(generated_at or datetime.now(timezone.utc))
    total_included = len(records)
    resolved_matching = total_matching if total_matching is not None else total_included

    if records:
        timestamps = [_ensure_utc(r.created_at) for r in records]
        earliest = _format_utc(min(timestamps))
        latest = _format_utc(max(timestamps))
        time_range = f"{earliest} — {latest}"
    else:
        time_range = "Sin registros"

    scope_label = _SCOPE_LABELS.get(scope, scope)

    lines: list[str] = [
        "# Reporte Profesional de Telemetría LLM — DMAI",
        "",
        "## 1. Encabezado del Reporte",
        "",
        "| Campo | Valor |",
        "| --- | --- |",
        f"| Fecha de generación | {_format_utc(now_utc)} |",
        f"| Alcance | {_escape_table_cell(scope_label)} |",
        f"| Registros incluidos | {total_included} |",
        f"| Total coincidente | {resolved_matching} |",
        f"| Rango temporal cubierto | {_escape_table_cell(time_range)} |",
    ]
    if limit_applied is not None:
        lines.append(f"| Límite aplicado | {limit_applied} |")

    if truncated:
        lines.extend(
            [
                "",
                (
                    f"> **Advertencia de truncado:** La selección contenía {resolved_matching} "
                    f"registros coincidentes, pero el reporte se limitó a los {total_included} más recientes "
                    f"(límite máximo: {limit_applied if limit_applied is not None else total_included})."
                ),
            ]
        )

    lines.extend(
        [
            "",
            "## 2. Resumen Ejecutivo",
            "",
            "### 2.1 Indicadores Clave (KPIs)",
            "",
            "| Métrica | Valor |",
            "| --- | ---: |",
            f"| Total de registros | {summary.total_interactions} |",
            f"| Logs (`telemetry_logs`) | {summary.log_count} |",
            f"| Errores (`telemetry_errors`) | {summary.error_count} |",
            f"| Latencia media | {_format_ms(summary.avg_latency_ms)} |",
            f"| Latencia p95 | {_format_ms(summary.p95_latency_ms)} |",
            f"| Errores / Fallbacks | {summary.error_fallback_count} ({summary.error_fallback_rate:.2f}%) |",
            f"| Guardrails activados | {summary.guardrail_triggered_count} |",
            "",
            "### 2.2 Distribución por Decisión",
            "",
            *_render_distribution_table("Decisión", summary.decision_counts, summary.total_interactions),
            "",
            "### 2.3 Distribución por Origen (`origin`)",
            "",
            *_render_distribution_table("Origen", summary.origin_counts, summary.total_interactions),
            "",
            "### 2.4 Distribución por Canal (`source`)",
            "",
            *_render_distribution_table("Canal", summary.source_counts, summary.total_interactions),
            "",
            "### 2.5 Distribución por Riesgo de Tiempo de Espera",
            "",
            *_render_distribution_table(
                "Nivel de riesgo", summary.timeout_risk_counts, summary.total_interactions
            ),
            "",
            "## 3. Detalle Auditable por Interacción",
            "",
        ]
    )

    if not records:
        lines.append("_No se incluyeron interacciones en este reporte._")
        return "\n".join(lines) + "\n"

    for idx, rec in enumerate(records, start=1):
        truncated_flags: list[str] = []
        if rec.query_truncated:
            truncated_flags.append("pregunta")
        if rec.response_truncated:
            truncated_flags.append("respuesta")
        trunc_label = ", ".join(truncated_flags) if truncated_flags else "No"

        lines.extend(
            [
                f"### 3.{idx} Interacción `{rec.interaction_id}`",
                "",
                "| Metadato | Valor |",
                "| --- | --- |",
                f"| ID de interacción | `{_escape_table_cell(rec.interaction_id)}` |",
                f"| Fecha (UTC) | {_format_utc(rec.created_at)} |",
                f"| Tipo de registro | {_escape_table_cell(rec.record_type)} |",
                f"| Origen (`origin`) | `{_escape_table_cell(rec.origin)}` |",
                f"| Canal (`source`) | {_escape_table_cell(rec.source) if rec.source else 'No aplica'} |",
                f"| Sesión | `{_escape_table_cell(rec.session_key)}` |",
                f"| Usuario (hash) | {_escape_table_cell(rec.user_id_hash)} |",
                f"| Intención | {_escape_table_cell(rec.intent)} |",
                f"| Decisión | {_escape_table_cell(rec.decision)} |",
                f"| LLM invocado | {'Sí' if rec.llm_invoked else 'No'} |",
                f"| Persistencia disponible | {'Sí' if rec.persistence_available else 'No'} |",
                f"| Latencia total | {_format_ms(rec.latency_ms)} |",
                f"| Espera en cola | {_format_ms(rec.queue_wait_ms)} |",
                f"| Generación LLM | {_format_ms(rec.generation_ms)} |",
                f"| Riesgo de timeout | {_escape_table_cell(rec.timeout_risk)} |",
                f"| Presupuesto cola / ratio | {_format_ms(rec.queue_timeout_budget_ms)} ({_format_ratio(rec.queue_timeout_ratio)}) |",
                f"| Presupuesto generación / ratio | {_format_ms(rec.generation_timeout_budget_ms)} ({_format_ratio(rec.generation_timeout_ratio)}) |",
                f"| Contenido truncado | {_escape_table_cell(trunc_label)} |",
                "",
                "#### Pregunta del usuario",
                "",
                _code_fence(rec.query or ""),
                "",
                "#### Respuesta del asistente",
                "",
            ]
        )

        if rec.response is None:
            lines.append("_Sin respuesta generada (interacción interrumpida, timeout o error)._")
        else:
            lines.append(_code_fence(rec.response))

        lines.extend(["", "#### Fuentes recuperadas", ""])
        if rec.sources:
            lines.extend(
                [
                    "| doc_id | Fuente | Puntuación |",
                    "| --- | --- | ---: |",
                ]
            )
            for src in rec.sources:
                score_str = f"{src.score:.4f}" if src.score is not None else "—"
                lines.append(
                    f"| {_escape_table_cell(src.doc_id)} | {_escape_table_cell(src.fuente)} | {score_str} |"
                )
        else:
            lines.append("No aplica")

        lines.extend(["", "#### Herramientas / flujos ejecutados", ""])
        if rec.executed_tools:
            for tool in rec.executed_tools:
                lines.append(f"- `{_escape_table_cell(tool)}`")
        else:
            lines.append("No aplica")

        if rec.guardrail_triggered or rec.failure_type or rec.guardrail_layer or rec.guardrail_reason or rec.error_code:
            lines.extend(
                [
                    "",
                    "#### Guardrails y fallos",
                    "",
                    "| Campo | Valor |",
                    "| --- | --- |",
                    f"| Guardrail activado | {'Sí' if rec.guardrail_triggered else 'No'} |",
                    f"| Tipo de fallo | {_escape_table_cell(rec.failure_type)} |",
                    f"| Capa afectada | {_escape_table_cell(rec.guardrail_layer)} |",
                    f"| Motivo | {_escape_table_cell(rec.guardrail_reason)} |",
                    f"| Código de error | {_escape_table_cell(rec.error_code)} |",
                ]
            )

        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
