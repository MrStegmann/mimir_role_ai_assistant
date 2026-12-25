"""Non-blocking, sanitized telemetry capture pipeline for LLM interactions."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import math
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from loguru import logger

from dmai_agent.api.schemas import (
    ORIGIN_TO_RECORD_TYPE,
    TelemetryEventIngestRequest,
    TelemetryOrigin,
    TelemetryRecord,
    TelemetryRecordType,
    TelemetrySource,
    TelemetrySourceRef,
)
from dmai_agent.observability.logging_setup import sanitize_log_text
from dmai_agent.persistence.telemetry_store import ERROR_FALLBACK_DECISIONS, TelemetryStore

_VALID_FAILURE_TYPES = frozenset({"security", "content", "structural", "validation", "runtime"})
_VALID_GUARDRAIL_LAYERS = frozenset({"input", "tool_guard", "output_verifier", "runtime"})
_VALID_TIMEOUT_RISKS = frozenset({"ok", "warning", "critical"})


def derive_source_from_session_key(session_key: str) -> TelemetrySource:
    """Derive canonical telemetry source ('discord' or 'backoffice') from session_key."""
    if str(session_key or "").startswith("admin:"):
        return "backoffice"
    return "discord"


def _derive_hmac_key(hash_salt: str | None, jwt_secret: str | None) -> bytes:
    cleaned_salt = (hash_salt or "").strip()
    if cleaned_salt:
        return cleaned_salt.encode("utf-8")
    base_secret = (jwt_secret or "dmai-telemetry-default-fallback").encode("utf-8")
    return hmac.new(base_secret, b"dmai-telemetry-user-hash", hashlib.sha256).digest()


def _truncate_text(text: str, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    return text[:max_chars], True


def _safe_float(value: Any, *, non_negative: bool = False) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    if non_negative and num < 0.0:
        return 0.0
    return num


def _extract_raw_user_id(session_key: str, user_id: str | None) -> str | None:
    if user_id and user_id.strip():
        return user_id.strip()
    cleaned_key = (session_key or "").strip()
    if cleaned_key.startswith("discord:dm:"):
        candidate = cleaned_key[len("discord:dm:") :].strip()
        if candidate:
            return candidate
    return None


def _extract_sources(state: dict[str, Any]) -> list[TelemetrySourceRef]:
    refs: list[TelemetrySourceRef] = []
    retrieved_docs = state.get("retrieved_docs") or []
    for doc in retrieved_docs:
        doc_id: str | None = None
        fuente: str | None = None
        score: float | None = None

        if isinstance(doc, dict):
            doc_id = doc.get("doc_id") or doc.get("chunk_id")
            payload = doc.get("payload")
            if isinstance(payload, dict):
                fuente = payload.get("fuente") or payload.get("source")
            fuente = fuente or doc.get("fuente") or doc.get("source")
            score = _safe_float(doc.get("score"))
        else:
            doc_id = getattr(doc, "doc_id", None) or getattr(doc, "chunk_id", None)
            payload = getattr(doc, "payload", None)
            if payload is not None:
                fuente = getattr(payload, "fuente", None) or getattr(payload, "source", None)
            fuente = fuente or getattr(doc, "fuente", None) or getattr(doc, "source", None)
            score = _safe_float(getattr(doc, "score", None))

        if fuente:
            cleaned_fuente = sanitize_log_text(str(fuente).strip())[:300]
            if cleaned_fuente:
                refs.append(
                    TelemetrySourceRef(
                        doc_id=str(doc_id)[:128] if doc_id else None,
                        fuente=cleaned_fuente,
                        score=score,
                    )
                )

    if not refs:
        for src in state.get("sources") or []:
            cleaned_src = sanitize_log_text(str(src).strip())[:300]
            if cleaned_src:
                refs.append(TelemetrySourceRef(doc_id=None, fuente=cleaned_src, score=None))

    return refs


def _extract_executed_tools(state: dict[str, Any]) -> list[str]:
    tools: list[str] = []
    seen: set[str] = set()

    def _add(name: str) -> None:
        cleaned = name.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            tools.append(cleaned)

    for key in ("executed_tools", "tools_used"):
        raw = state.get(key)
        if isinstance(raw, (list, tuple)):
            for item in raw:
                if item:
                    _add(str(item))

    if not tools:
        intent = str(state.get("intent") or "")
        if intent == "character_creation" or state.get("character_sheet") is not None:
            _add("character_flow")
        if state.get("retrieved_docs") or state.get("sources"):
            _add("rules_rag")
        if state.get("csv_tool_used"):
            _add("csv_mongo_tool")

    return tools


class TelemetryPipeline:
    """Builds sanitized TelemetryRecords and persists them asynchronously without blocking requests."""

    def __init__(
        self,
        store: TelemetryStore,
        *,
        enabled: bool = True,
        max_query_chars: int = 8000,
        max_response_chars: int = 16000,
        write_timeout_seconds: float = 3.0,
        hash_salt: str | None = None,
        jwt_secret: str | None = None,
    ) -> None:
        self.store = store
        self.enabled = bool(enabled)
        self.max_query_chars = max(200, int(max_query_chars))
        self.max_response_chars = max(200, int(max_response_chars))
        self.write_timeout_seconds = max(0.05, float(write_timeout_seconds))
        self._hmac_key = _derive_hmac_key(hash_salt, jwt_secret)
        self._pending_tasks: set[asyncio.Task[None]] = set()

    def pseudonymize_user_id(self, raw_user_id: str | None) -> str | None:
        """Compute a stable HMAC-SHA256 hex digest without storing the raw user ID."""
        if not raw_user_id or not raw_user_id.strip():
            return None
        return hmac.new(
            self._hmac_key,
            raw_user_id.strip().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def classify_interaction(
        self,
        decision: str,
        *,
        record_type_override: TelemetryRecordType | None = None,
        origin_override: TelemetryOrigin | None = None,
    ) -> tuple[TelemetryRecordType, TelemetryOrigin]:
        """Classify an interaction strictly into telemetry_logs or telemetry_errors using the closed catalog."""
        if origin_override is not None:
            if origin_override not in ORIGIN_TO_RECORD_TYPE:
                raise ValueError(f"origin fuera del catálogo cerrado: {origin_override!r}")
            expected_rt = ORIGIN_TO_RECORD_TYPE[origin_override]
            if record_type_override is not None and record_type_override != expected_rt:
                raise ValueError(
                    f"record_type={record_type_override!r} incoherente con origin={origin_override!r}"
                )
            return expected_rt, origin_override

        is_error = decision in ERROR_FALLBACK_DECISIONS or record_type_override == "error"
        if is_error:
            return "error", "error_agent_api"
        return "log", "log_interaction"

    def build_record(
        self,
        *,
        source: TelemetrySource | None,
        session_key: str,
        query: str,
        state: dict[str, Any] | None = None,
        user_id: str | None = None,
        latency_ms: float | None = None,
        decision_override: str | None = None,
        record_type_override: TelemetryRecordType | None = None,
        origin_override: TelemetryOrigin | None = None,
        error_code: str | None = None,
        failure_type_override: str | None = None,
        guardrail_layer_override: str | None = None,
        guardrail_reason_override: str | None = None,
        interaction_id: str | None = None,
        created_at: datetime | None = None,
    ) -> TelemetryRecord:
        """Construct a sanitized, bounded TelemetryRecord ready for persistence."""
        st = state or {}

        sanitized_session = sanitize_log_text(str(session_key or "").strip())
        sanitized_query = sanitize_log_text(str(query or ""))
        final_query, query_truncated = _truncate_text(sanitized_query, self.max_query_chars)

        raw_response = st.get("response")
        if raw_response is None:
            final_response: str | None = None
            response_truncated = False
        else:
            sanitized_response = sanitize_log_text(str(raw_response))
            final_response, response_truncated = _truncate_text(
                sanitized_response, self.max_response_chars
            )

        raw_user = _extract_raw_user_id(session_key, user_id)
        user_id_hash = self.pseudonymize_user_id(raw_user)

        sources = _extract_sources(st)
        executed_tools = _extract_executed_tools(st)
        retrieved_count = len(sources)

        decision = str(decision_override or st.get("decision") or "no_data_cutoff").strip() or "no_data_cutoff"
        intent = str(st.get("intent") or "rules_query").strip() or "rules_query"
        record_type, origin = self.classify_interaction(
            decision,
            record_type_override=record_type_override,
            origin_override=origin_override,
        )

        timeout_risk_raw = str(st.get("timeout_risk") or "ok").strip()
        timeout_risk = timeout_risk_raw if timeout_risk_raw in _VALID_TIMEOUT_RISKS else "ok"

        failure_raw = failure_type_override or st.get("failure_type")
        failure_type = failure_raw if failure_raw in _VALID_FAILURE_TYPES else None

        layer_raw = guardrail_layer_override or st.get("guardrail_layer")
        guardrail_layer = layer_raw if layer_raw in _VALID_GUARDRAIL_LAYERS else None

        reason_raw = guardrail_reason_override or st.get("guardrail_reason")
        guardrail_reason: str | None = None
        if reason_raw is not None:
            cleaned_reason = sanitize_log_text(str(reason_raw).strip())
            if cleaned_reason:
                guardrail_reason = cleaned_reason[:300]

        safe_error_code: str | None = None
        if error_code is not None:
            cleaned_code = sanitize_log_text(str(error_code).strip())
            if cleaned_code:
                safe_error_code = cleaned_code[:100]

        resolved_latency = _safe_float(
            latency_ms if latency_ms is not None else st.get("latency_ms"),
            non_negative=True,
        )

        record_ts = created_at or datetime.now(timezone.utc)
        if record_ts.tzinfo is None:
            record_ts = record_ts.replace(tzinfo=timezone.utc)
        else:
            record_ts = record_ts.astimezone(timezone.utc)

        return TelemetryRecord(
            interaction_id=interaction_id or str(uuid4()),
            created_at=record_ts,
            record_type=record_type,
            origin=origin,
            source=source,
            session_key=sanitized_session,
            user_id_hash=user_id_hash,
            query=final_query,
            query_truncated=query_truncated,
            response=final_response,
            response_truncated=response_truncated,
            intent=intent,
            decision=decision,
            llm_invoked=bool(st.get("llm_invoked", False)),
            persistence_available=bool(st.get("persistence_available", True)),
            latency_ms=resolved_latency,
            queue_wait_ms=_safe_float(st.get("queue_wait_ms"), non_negative=True),
            generation_ms=_safe_float(st.get("generation_ms"), non_negative=True),
            timeout_risk=timeout_risk,  # type: ignore[arg-type]
            generation_timeout_budget_ms=_safe_float(
                st.get("generation_timeout_budget_ms"), non_negative=True
            ),
            queue_timeout_budget_ms=_safe_float(
                st.get("queue_timeout_budget_ms"), non_negative=True
            ),
            generation_timeout_ratio=_safe_float(
                st.get("generation_timeout_ratio"), non_negative=True
            ),
            queue_timeout_ratio=_safe_float(
                st.get("queue_timeout_ratio"), non_negative=True
            ),
            retrieved_count=retrieved_count,
            max_score=_safe_float(st.get("max_score")),
            sources=sources,
            executed_tools=executed_tools,
            guardrail_triggered=bool(st.get("guardrail_triggered", False)),
            failure_type=failure_type,  # type: ignore[arg-type]
            guardrail_layer=guardrail_layer,  # type: ignore[arg-type]
            guardrail_reason=guardrail_reason,
            error_code=safe_error_code,
        )

    def build_event_record(
        self,
        event: TelemetryEventIngestRequest,
        *,
        interaction_id: str | None = None,
        created_at: datetime | None = None,
    ) -> TelemetryRecord:
        """Build a sanitized TelemetryRecord from a centralized component log/error ingestion request."""
        if event.origin not in ORIGIN_TO_RECORD_TYPE:
            raise ValueError(f"origin fuera del catálogo cerrado: {event.origin!r}")
        record_type = ORIGIN_TO_RECORD_TYPE[event.origin]
        is_error = record_type == "error"

        sanitized_session = sanitize_log_text(str(event.session_key or "system").strip()) or "system"
        sanitized_query = sanitize_log_text(str(event.message or ""))
        final_query, query_truncated = _truncate_text(sanitized_query, self.max_query_chars)

        if event.detail is None:
            final_response: str | None = None
            response_truncated = False
        else:
            sanitized_detail = sanitize_log_text(str(event.detail))
            final_response, response_truncated = _truncate_text(
                sanitized_detail, self.max_response_chars
            )

        raw_user = _extract_raw_user_id(sanitized_session, event.user_id)
        user_id_hash = self.pseudonymize_user_id(raw_user)

        safe_error_code: str | None = None
        if event.error_code is not None:
            cleaned_code = sanitize_log_text(str(event.error_code).strip())
            if cleaned_code:
                safe_error_code = cleaned_code[:100]

        failure_type = event.failure_type if event.failure_type in _VALID_FAILURE_TYPES else ("runtime" if is_error else None)
        guardrail_layer = event.guardrail_layer if event.guardrail_layer in _VALID_GUARDRAIL_LAYERS else ("runtime" if is_error else None)

        record_ts = created_at or datetime.now(timezone.utc)
        if record_ts.tzinfo is None:
            record_ts = record_ts.replace(tzinfo=timezone.utc)
        else:
            record_ts = record_ts.astimezone(timezone.utc)

        return TelemetryRecord(
            interaction_id=interaction_id or str(uuid4()),
            created_at=record_ts,
            record_type=record_type,
            origin=event.origin,
            source=event.source,
            session_key=sanitized_session,
            user_id_hash=user_id_hash,
            query=final_query,
            query_truncated=query_truncated,
            response=final_response,
            response_truncated=response_truncated,
            intent="system_event",
            decision="component_error" if is_error else "component_log",
            llm_invoked=False,
            persistence_available=True,
            latency_ms=_safe_float(event.latency_ms, non_negative=True),
            queue_wait_ms=None,
            generation_ms=None,
            timeout_risk="ok",
            generation_timeout_budget_ms=None,
            queue_timeout_budget_ms=None,
            generation_timeout_ratio=None,
            queue_timeout_ratio=None,
            retrieved_count=0,
            max_score=None,
            sources=[],
            executed_tools=[],
            guardrail_triggered=False,
            failure_type=failure_type,  # type: ignore[arg-type]
            guardrail_layer=guardrail_layer,  # type: ignore[arg-type]
            guardrail_reason=final_query[:300] if is_error and final_query else None,
            error_code=safe_error_code,
        )

    def enqueue_event(self, event: TelemetryEventIngestRequest) -> asyncio.Task[None] | None:
        """Schedule non-blocking persistence for a centralized component event; never raises."""
        if not self.enabled:
            return None
        try:
            record = self.build_event_record(event)
            loop = asyncio.get_running_loop()
        except Exception as exc:
            logger.bind(
                event="telemetry_event_enqueue_skipped",
                error_type=type(exc).__name__,
            ).warning("No se pudo encolar el evento de telemetría.")
            return None

        task = loop.create_task(self._persist_record(record))
        self._pending_tasks.add(task)
        task.add_done_callback(self._pending_tasks.discard)
        return task

    def enqueue(self, **kwargs: Any) -> asyncio.Task[None] | None:
        """Schedule non-blocking telemetry persistence; never raises to callers."""
        if not self.enabled:
            return None
        try:
            record = self.build_record(**kwargs)
            loop = asyncio.get_running_loop()
        except Exception as exc:
            logger.bind(
                event="telemetry_enqueue_skipped",
                error_type=type(exc).__name__,
            ).warning("No se pudo encolar el registro de telemetría.")
            return None

        task = loop.create_task(self._persist_record(record))
        self._pending_tasks.add(task)
        task.add_done_callback(self._pending_tasks.discard)
        return task

    async def _persist_record(self, record: TelemetryRecord) -> None:
        try:
            await asyncio.wait_for(
                self.store.insert_record(record),
                timeout=self.write_timeout_seconds,
            )
            logger.bind(
                event="telemetry_recorded",
                interaction_id=record.interaction_id,
                record_type=record.record_type,
                origin=record.origin,
                source=record.source,
                decision=record.decision,
                timeout_risk=record.timeout_risk,
            ).debug("Interacción de telemetría persistida.")
        except asyncio.TimeoutError:
            logger.bind(
                event="telemetry_write_timeout",
                interaction_id=record.interaction_id,
                record_type=record.record_type,
                origin=record.origin,
                source=record.source,
                timeout_seconds=self.write_timeout_seconds,
            ).warning("Timeout al persistir telemetría en MongoDB; respuesta al usuario no afectada.")
        except Exception as exc:
            logger.bind(
                event="telemetry_write_failed",
                interaction_id=record.interaction_id,
                record_type=record.record_type,
                origin=record.origin,
                source=record.source,
                error_type=type(exc).__name__,
            ).warning("Error al persistir telemetría en MongoDB; respuesta al usuario no afectada.")

    async def flush(self, timeout_seconds: float = 5.0) -> None:
        """Wait for any in-flight telemetry write tasks during graceful shutdown."""
        if not self._pending_tasks:
            return
        pending = list(self._pending_tasks)
        try:
            await asyncio.wait_for(
                asyncio.gather(*pending, return_exceptions=True),
                timeout=max(0.1, timeout_seconds),
            )
        except asyncio.TimeoutError:
            for task in pending:
                if not task.done():
                    task.cancel()
            logger.bind(
                event="telemetry_flush_timeout",
                pending_count=sum(1 for t in pending if not t.done()),
            ).warning("Timeout durante flush de telemetría en cierre del servicio.")
