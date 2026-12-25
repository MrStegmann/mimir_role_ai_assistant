"""Centralized telemetry ingestion endpoint for internal services (discord-bot)."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, status
from loguru import logger

from dmai_agent.api.schemas import (
    ORIGIN_TO_RECORD_TYPE,
    TelemetryEventIngestRequest,
    TelemetryEventIngestResponse,
)

router = APIRouter(
    prefix="/telemetry",
    tags=["telemetry-ingest"],
)


def _extract_service_token(request: Request) -> str:
    header_token = request.headers.get("X-Agent-Service-Token", "").strip()
    if header_token:
        return header_token
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return ""


def verify_telemetry_service_token(request: Request) -> None:
    """Authenticate internal callers using AGENT_SERVICE_TOKEN (X-Agent-Service-Token or Bearer)."""
    runtime = request.app.state.runtime
    expected = str(getattr(runtime.settings, "agent_service_token", "") or "")
    provided = _extract_service_token(request)
    if not expected or not provided or not hmac.compare_digest(provided, expected):
        logger.bind(
            event="harness_guardrail",
            failure_type="security",
            layer="input",
            reason="unauthorized_telemetry_ingest",
        ).warning("Petición /telemetry/events rechazada por credencial de servicio inválida o ausente.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credencial de servicio ausente o inválida.",
        )


@router.post(
    "/events",
    response_model=TelemetryEventIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_telemetry_service_token)],
)
async def ingest_telemetry_event(
    payload: TelemetryEventIngestRequest,
    request: Request,
) -> TelemetryEventIngestResponse:
    """Validate against the closed origin catalog and enqueue non-blocking persistence in dmai_telemetry."""
    record_type = ORIGIN_TO_RECORD_TYPE[payload.origin]
    runtime = request.app.state.runtime
    pipeline = getattr(runtime, "telemetry_pipeline", None)
    if pipeline is not None:
        pipeline.enqueue_event(payload)
    return TelemetryEventIngestResponse(
        accepted=True,
        record_type=record_type,
        origin=payload.origin,
    )
