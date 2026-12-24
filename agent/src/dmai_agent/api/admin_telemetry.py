"""Protected /admin/telemetry/* endpoints for KPIs, filtering, detail inspection, and CSV/JSON reports."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from pymongo.errors import PyMongoError

from dmai_agent.api.admin_auth import get_current_admin
from dmai_agent.api.schemas import (
    TelemetryExportReport,
    TelemetryListResponse,
    TelemetryRecord,
    TelemetrySource,
    TelemetrySummary,
    TelemetryTimeoutRisk,
)
from dmai_agent.persistence.telemetry_store import TelemetryFilters, TelemetryStore

router = APIRouter(
    prefix="/admin/telemetry",
    tags=["admin-telemetry"],
    dependencies=[Depends(get_current_admin)],
)

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_CSV_COLUMNS = [
    "interaction_id",
    "created_at",
    "source",
    "session_key",
    "user_id_hash",
    "query",
    "query_truncated",
    "response",
    "response_truncated",
    "intent",
    "decision",
    "llm_invoked",
    "persistence_available",
    "latency_ms",
    "queue_wait_ms",
    "generation_ms",
    "timeout_risk",
    "generation_timeout_budget_ms",
    "queue_timeout_budget_ms",
    "generation_timeout_ratio",
    "queue_timeout_ratio",
    "retrieved_count",
    "max_score",
    "sources",
    "executed_tools",
    "guardrail_triggered",
    "failure_type",
    "guardrail_layer",
    "guardrail_reason",
    "error_code",
]


def _csv_safe(value: object) -> str:
    """Escape cell values against spreadsheet formula injection (=, +, -, @, tab, CR)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if text and (text[0] in _CSV_FORMULA_PREFIXES or text.lstrip().startswith(_CSV_FORMULA_PREFIXES)):
        return "'" + text
    return text


def _build_filters(
    *,
    from_date: datetime | None,
    to_date: datetime | None,
    source: TelemetrySource | None,
    decision: str | None,
    timeout_risk: TelemetryTimeoutRisk | None,
    guardrail_triggered: bool | None,
    q: str | None,
) -> TelemetryFilters:
    if from_date is not None and to_date is not None:
        from_cmp = from_date if from_date.tzinfo else from_date.replace(tzinfo=timezone.utc)
        to_cmp = to_date if to_date.tzinfo else to_date.replace(tzinfo=timezone.utc)
        if from_cmp > to_cmp:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="from_date no puede ser posterior a to_date.",
            )
    return TelemetryFilters(
        from_date=from_date,
        to_date=to_date,
        source=source,
        decision=decision.strip() if decision and decision.strip() else None,
        timeout_risk=timeout_risk,
        guardrail_triggered=guardrail_triggered,
        q=q.strip() if q and q.strip() else None,
    )


def _get_store(request: Request) -> TelemetryStore:
    runtime = request.app.state.runtime
    store: TelemetryStore | None = getattr(runtime, "telemetry_store", None)
    if store is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El almacenamiento de telemetría no está inicializado.",
        )
    return store


def _render_csv(records: list[TelemetryRecord]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(_CSV_COLUMNS)
    for rec in records:
        sources_summary = "; ".join(
            f"{s.fuente} ({s.score:.4f})" if s.score is not None else s.fuente
            for s in rec.sources
        )
        tools_summary = ", ".join(rec.executed_tools)
        writer.writerow(
            [
                _csv_safe(rec.interaction_id),
                _csv_safe(rec.created_at.isoformat()),
                _csv_safe(rec.source),
                _csv_safe(rec.session_key),
                _csv_safe(rec.user_id_hash),
                _csv_safe(rec.query),
                _csv_safe(rec.query_truncated),
                _csv_safe(rec.response),
                _csv_safe(rec.response_truncated),
                _csv_safe(rec.intent),
                _csv_safe(rec.decision),
                _csv_safe(rec.llm_invoked),
                _csv_safe(rec.persistence_available),
                _csv_safe(rec.latency_ms),
                _csv_safe(rec.queue_wait_ms),
                _csv_safe(rec.generation_ms),
                _csv_safe(rec.timeout_risk),
                _csv_safe(rec.generation_timeout_budget_ms),
                _csv_safe(rec.queue_timeout_budget_ms),
                _csv_safe(rec.generation_timeout_ratio),
                _csv_safe(rec.queue_timeout_ratio),
                _csv_safe(rec.retrieved_count),
                _csv_safe(rec.max_score),
                _csv_safe(sources_summary),
                _csv_safe(tools_summary),
                _csv_safe(rec.guardrail_triggered),
                _csv_safe(rec.failure_type),
                _csv_safe(rec.guardrail_layer),
                _csv_safe(rec.guardrail_reason),
                _csv_safe(rec.error_code),
            ]
        )
    return buffer.getvalue()


@router.get("/summary", response_model=TelemetrySummary)
async def get_telemetry_summary(
    request: Request,
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    source: TelemetrySource | None = Query(default=None),
    decision: str | None = Query(default=None),
    timeout_risk: TelemetryTimeoutRisk | None = Query(default=None),
    guardrail_triggered: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
) -> TelemetrySummary:
    """Return aggregated KPIs for the currently active telemetry filters."""
    filters = _build_filters(
        from_date=from_date,
        to_date=to_date,
        source=source,
        decision=decision,
        timeout_risk=timeout_risk,
        guardrail_triggered=guardrail_triggered,
        q=q,
    )
    store = _get_store(request)
    try:
        return await store.get_summary(filters)
    except PyMongoError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo consultar el resumen de telemetría en MongoDB.",
        ) from exc


@router.get("", response_model=TelemetryListResponse)
async def list_telemetry(
    request: Request,
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    source: TelemetrySource | None = Query(default=None),
    decision: str | None = Query(default=None),
    timeout_risk: TelemetryTimeoutRisk | None = Query(default=None),
    guardrail_triggered: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> TelemetryListResponse:
    """Return a paginated, filterable list of recorded LLM interactions."""
    filters = _build_filters(
        from_date=from_date,
        to_date=to_date,
        source=source,
        decision=decision,
        timeout_risk=timeout_risk,
        guardrail_triggered=guardrail_triggered,
        q=q,
    )
    store = _get_store(request)
    try:
        return await store.list_records(filters, page=page, page_size=page_size)
    except PyMongoError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo consultar el listado de telemetría en MongoDB.",
        ) from exc


@router.get("/export")
async def export_telemetry(
    request: Request,
    format: Literal["csv", "json"] = Query(...),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    source: TelemetrySource | None = Query(default=None),
    decision: str | None = Query(default=None),
    timeout_risk: TelemetryTimeoutRisk | None = Query(default=None),
    guardrail_triggered: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
) -> Response:
    """Export filtered telemetry records as formula-safe CSV or structured JSON report."""
    filters = _build_filters(
        from_date=from_date,
        to_date=to_date,
        source=source,
        decision=decision,
        timeout_risk=timeout_risk,
        guardrail_triggered=guardrail_triggered,
        q=q,
    )
    runtime = request.app.state.runtime
    store = _get_store(request)
    limit = int(getattr(runtime.settings, "telemetry_export_max_records", 5000))

    try:
        records, total_matching, truncated = await store.export_records(filters, limit=limit)
        if total_matching == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No hay registros de telemetría para los filtros seleccionados.",
            )
        timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        headers = {
            "X-Telemetry-Export-Count": str(len(records)),
            "X-Telemetry-Total-Matching": str(total_matching),
            "X-Telemetry-Limit": str(limit),
            "X-Telemetry-Truncated": "true" if truncated else "false",
        }

        if format == "csv":
            csv_body = _render_csv(records)
            headers["Content-Disposition"] = (
                f'attachment; filename="telemetria-dmai-{timestamp_str}.csv"'
            )
            return Response(
                content=csv_body.encode("utf-8"),
                media_type="text/csv; charset=utf-8",
                headers=headers,
            )

        summary = await store.get_summary(filters)
        report = TelemetryExportReport(
            generated_at=datetime.now(timezone.utc),
            filters=filters.to_query_dict(),
            total_matching=total_matching,
            exported_count=len(records),
            limit_applied=limit,
            truncated=truncated,
            summary=summary,
            items=records,
        )
        headers["Content-Disposition"] = (
            f'attachment; filename="telemetria-dmai-{timestamp_str}.json"'
        )
        return Response(
            content=report.model_dump_json(indent=2),
            media_type="application/json; charset=utf-8",
            headers=headers,
        )
    except HTTPException:
        raise
    except PyMongoError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo generar el informe de telemetría desde MongoDB.",
        ) from exc


@router.get("/{interaction_id}", response_model=TelemetryRecord)
async def get_telemetry_detail(
    interaction_id: str,
    request: Request,
) -> TelemetryRecord:
    """Return the complete TelemetryRecord for a single interaction_id."""
    store = _get_store(request)
    try:
        record = await store.get_record_by_id(interaction_id)
    except PyMongoError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo consultar el detalle de telemetría en MongoDB.",
        ) from exc

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Interacción '{interaction_id}' no encontrada.",
        )
    return record
