"""MongoDB persistence repository for LLM telemetry in dmai_telemetry (telemetry_logs & telemetry_errors)."""

from __future__ import annotations

import asyncio
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError, PyMongoError

from dmai_agent.api.schemas import (
    ORIGIN_TO_RECORD_TYPE,
    TelemetryListItem,
    TelemetryListResponse,
    TelemetryOrigin,
    TelemetryRecord,
    TelemetryRecordType,
    TelemetrySummary,
)
from dmai_agent.concurrency.write_serializer import WriteSerializer

DEFAULT_TELEMETRY_DB = "dmai_telemetry"
LOGS_COLLECTION_NAME = "telemetry_logs"
ERRORS_COLLECTION_NAME = "telemetry_errors"
PREVIEW_MAX_CHARS = 160
ERROR_FALLBACK_DECISIONS: frozenset[str] = frozenset(
    {
        "llm_timeout_fallback",
        "system_busy",
        "temporary_unavailable",
        "cancelled",
        "runtime_error",
    }
)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _truncate_preview(text: str | None, limit: int = PREVIEW_MAX_CHARS) -> str | None:
    if text is None:
        return None
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(1, limit - 1)].rstrip() + "…"


def _compute_p95(values: list[float]) -> float | None:
    if not values:
        return None
    sorted_vals = sorted(values)
    idx = math.ceil(0.95 * len(sorted_vals)) - 1
    idx = max(0, min(idx, len(sorted_vals) - 1))
    return round(float(sorted_vals[idx]), 2)


def _record_sort_key(created_at: datetime | None, interaction_id: str) -> tuple[float, str]:
    ts = _ensure_utc(created_at) or datetime.fromtimestamp(0, tz=timezone.utc)
    # Negate timestamp so ascending sort orders newest first, ties broken by interaction_id ASC.
    return (-ts.timestamp(), interaction_id)


def validate_record_type_and_origin(
    record_type: str | None,
    origin: str | None,
) -> tuple[str | None, str | None]:
    """Validate coherence between record_type ('all'/'log'/'error') and closed-catalog origin."""
    rt = (record_type or "all").strip().lower()
    if rt not in ("all", "log", "error"):
        raise ValueError(f"record_type inválido: {record_type!r}. Valores permitidos: all, log, error.")

    orig = origin.strip() if isinstance(origin, str) and origin.strip() else None
    if orig is not None:
        if orig not in ORIGIN_TO_RECORD_TYPE:
            raise ValueError(f"origin fuera del catálogo cerrado: {orig!r}.")
        expected_rt = ORIGIN_TO_RECORD_TYPE[orig]  # type: ignore[index]
        if rt != "all" and rt != expected_rt:
            raise ValueError(
                f"Combinación incoherente: record_type={rt!r} no admite origin={orig!r} (esperado {expected_rt!r})."
            )
    return rt, orig


@dataclass(frozen=True)
class TelemetryFilters:
    """Validated filter parameters shared by summary, list, and export queries."""

    from_date: datetime | None = None
    to_date: datetime | None = None
    record_type: str | None = "all"
    origin: str | None = None
    source: str | None = None
    decision: str | None = None
    timeout_risk: str | None = None
    guardrail_triggered: bool | None = None
    q: str | None = None

    def to_query_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {}
        from_utc = _ensure_utc(self.from_date)
        to_utc = _ensure_utc(self.to_date)
        if from_utc is not None:
            payload["from_date"] = from_utc.isoformat()
        if to_utc is not None:
            payload["to_date"] = to_utc.isoformat()
        if self.record_type and self.record_type != "all":
            payload["record_type"] = self.record_type
        if self.origin:
            payload["origin"] = self.origin
        if self.source:
            payload["source"] = self.source
        if self.decision:
            payload["decision"] = self.decision
        if self.timeout_risk:
            payload["timeout_risk"] = self.timeout_risk
        if self.guardrail_triggered is not None:
            payload["guardrail_triggered"] = self.guardrail_triggered
        if self.q and self.q.strip():
            payload["q"] = self.q.strip()
        return payload


def build_mongo_filter(filters: TelemetryFilters | None) -> dict[str, Any]:
    """Build a MongoDB match dictionary from validated TelemetryFilters."""
    if filters is None:
        return {}
    query: dict[str, Any] = {}

    from_utc = _ensure_utc(filters.from_date)
    to_utc = _ensure_utc(filters.to_date)
    if from_utc is not None or to_utc is not None:
        date_filter: dict[str, datetime] = {}
        if from_utc is not None:
            date_filter["$gte"] = from_utc
        if to_utc is not None:
            date_filter["$lte"] = to_utc
        query["created_at"] = date_filter

    if filters.origin:
        query["origin"] = filters.origin
    if filters.source:
        query["source"] = filters.source
    if filters.decision:
        query["decision"] = filters.decision
    if filters.timeout_risk:
        query["timeout_risk"] = filters.timeout_risk
    if filters.guardrail_triggered is not None:
        query["guardrail_triggered"] = bool(filters.guardrail_triggered)

    if filters.q and filters.q.strip():
        escaped = re.escape(filters.q.strip())
        query["$or"] = [
            {"query": {"$regex": escaped, "$options": "i"}},
            {"response": {"$regex": escaped, "$options": "i"}},
        ]

    return query


def _doc_to_record(doc: dict[str, Any], *, default_record_type: TelemetryRecordType = "log") -> TelemetryRecord:
    cleaned = {k: v for k, v in doc.items() if k != "_id"}
    if isinstance(cleaned.get("created_at"), datetime):
        cleaned["created_at"] = _ensure_utc(cleaned["created_at"])
    cleaned.setdefault("record_type", default_record_type)
    if "origin" not in cleaned or cleaned["origin"] is None:
        cleaned["origin"] = "error_agent_api" if cleaned["record_type"] == "error" else "log_interaction"
    return TelemetryRecord.model_validate(cleaned)


def _doc_to_list_item(doc: dict[str, Any], *, default_record_type: TelemetryRecordType = "log") -> TelemetryListItem:
    created_at = doc.get("created_at")
    if isinstance(created_at, datetime):
        created_at = _ensure_utc(created_at)
    record_type: TelemetryRecordType = doc.get("record_type") or default_record_type
    origin: TelemetryOrigin = doc.get("origin") or (
        "error_agent_api" if record_type == "error" else "log_interaction"
    )
    return TelemetryListItem(
        interaction_id=str(doc["interaction_id"]),
        created_at=created_at,
        record_type=record_type,
        origin=origin,
        source=doc.get("source"),
        session_key=str(doc["session_key"]),
        user_id_hash=doc.get("user_id_hash"),
        query_preview=_truncate_preview(str(doc.get("query") or "")) or "",
        response_preview=_truncate_preview(doc.get("response")),
        intent=str(doc.get("intent") or "rules_query"),
        decision=str(doc.get("decision") or "no_data_cutoff"),
        latency_ms=doc.get("latency_ms"),
        timeout_risk=doc.get("timeout_risk") or "ok",
        guardrail_triggered=bool(doc.get("guardrail_triggered", False)),
        retrieved_count=int(doc.get("retrieved_count") or 0),
        executed_tools=list(doc.get("executed_tools") or []),
        query_truncated=bool(doc.get("query_truncated", False)),
        response_truncated=bool(doc.get("response_truncated", False)),
    )


def compute_summary_from_records(records: list[TelemetryRecord]) -> TelemetrySummary:
    """Compute exact aggregated KPIs purely in memory for a subset of TelemetryRecords."""
    total = len(records)
    log_count = 0
    error_count = 0
    latencies: list[float] = []
    guardrail_count = 0
    error_fallback_count = 0
    timeout_risk_counts: dict[str, int] = {"ok": 0, "warning": 0, "critical": 0}
    decision_counts: dict[str, int] = {}
    origin_counts: dict[str, int] = {}
    source_counts: dict[str, int] = {}

    for rec in records:
        if rec.record_type == "error":
            error_count += 1
        else:
            log_count += 1

        origin = str(rec.origin or ("error_agent_api" if rec.record_type == "error" else "log_interaction"))
        origin_counts[origin] = origin_counts.get(origin, 0) + 1

        if rec.latency_ms is not None and not isinstance(rec.latency_ms, bool):
            latencies.append(float(rec.latency_ms))
        if rec.guardrail_triggered:
            guardrail_count += 1

        decision = str(rec.decision or "unknown")
        decision_counts[decision] = decision_counts.get(decision, 0) + 1
        if rec.record_type == "error" or decision in ERROR_FALLBACK_DECISIONS:
            error_fallback_count += 1

        if rec.source:
            source = str(rec.source)
            source_counts[source] = source_counts.get(source, 0) + 1

        risk = str(rec.timeout_risk or "ok")
        timeout_risk_counts[risk] = timeout_risk_counts.get(risk, 0) + 1

    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else None
    p95_latency = _compute_p95(latencies)
    error_rate = round((error_fallback_count / total) * 100.0, 2) if total > 0 else 0.0

    return TelemetrySummary(
        total_interactions=total,
        log_count=log_count,
        error_count=error_count,
        avg_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        error_fallback_count=error_fallback_count,
        error_fallback_rate=error_rate,
        guardrail_triggered_count=guardrail_count,
        timeout_risk_counts=timeout_risk_counts,
        decision_counts=decision_counts,
        origin_counts=origin_counts,
        source_counts=source_counts,
    )


class TelemetryStore:
    """Async MongoDB repository over dmai_telemetry with separated telemetry_logs and telemetry_errors."""

    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        client: Any | None = None,
        retention_days: int = 90,
        server_selection_timeout_ms: int = 5000,
        write_serializer: WriteSerializer | None = None,
    ) -> None:
        if client is None and (not uri or not uri.strip()):
            raise ValueError("MONGO_URI es obligatorio cuando no se inyecta un cliente MongoDB.")
        resolved_db = (db_name or DEFAULT_TELEMETRY_DB).strip() or DEFAULT_TELEMETRY_DB
        self.uri = (uri or "").strip()
        self.db_name = resolved_db
        self.retention_days = max(1, int(retention_days))
        self.write_serializer = write_serializer or WriteSerializer()
        self._owns_client = client is None
        self._client = client or AsyncIOMotorClient(
            self.uri,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
            connectTimeoutMS=server_selection_timeout_ms,
        )
        self._db = self._client[resolved_db]
        self.logs_collection = self._db[LOGS_COLLECTION_NAME]
        self.errors_collection = self._db[ERRORS_COLLECTION_NAME]
        self._indexes_ensured = False

    def _target_collections(
        self,
        filters: TelemetryFilters | None,
    ) -> list[tuple[TelemetryRecordType, Any]]:
        rt_raw = filters.record_type if filters else "all"
        orig_raw = filters.origin if filters else None
        rt, orig = validate_record_type_and_origin(rt_raw, orig_raw)

        if orig is not None:
            expected = ORIGIN_TO_RECORD_TYPE[orig]  # type: ignore[index]
            if expected == "error":
                return [("error", self.errors_collection)]
            return [("log", self.logs_collection)]

        if rt == "log":
            return [("log", self.logs_collection)]
        if rt == "error":
            return [("error", self.errors_collection)]
        return [("log", self.logs_collection), ("error", self.errors_collection)]

    async def ensure_indexes(self) -> bool:
        """Idempotently create required indexes and sync ttl_created_at on BOTH collections."""
        expire_seconds = self.retention_days * 86400
        try:
            for col_name, col in (
                (LOGS_COLLECTION_NAME, self.logs_collection),
                (ERRORS_COLLECTION_NAME, self.errors_collection),
            ):
                await col.create_index(
                    [("interaction_id", ASCENDING)],
                    unique=True,
                    name="uq_interaction_id",
                )
                await self._ensure_ttl_index(col_name, col, expire_seconds)
                await col.create_index(
                    [("created_at", DESCENDING)],
                    name="idx_created_at_desc",
                )
                await col.create_index(
                    [("origin", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_origin_created_at",
                )
                await col.create_index(
                    [("source", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_source_created_at",
                )
                await col.create_index(
                    [("decision", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_decision_created_at",
                )
                await col.create_index(
                    [("timeout_risk", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_timeout_risk_created_at",
                )
                await col.create_index(
                    [("guardrail_triggered", ASCENDING), ("created_at", DESCENDING)],
                    name="idx_guardrail_created_at",
                )
            self._indexes_ensured = True
            return True
        except PyMongoError as exc:
            logger.warning(f"No se pudieron crear índices de telemetría en MongoDB: {type(exc).__name__}")
            return False

    async def _ensure_ttl_index(self, col_name: str, col: Any, expire_seconds: int) -> None:
        index_info: dict[str, Any] = {}
        index_info_fn = getattr(col, "index_information", None)
        if callable(index_info_fn):
            try:
                index_info = await index_info_fn()
            except PyMongoError:
                index_info = {}

        existing = index_info.get("ttl_created_at") if isinstance(index_info, dict) else None
        if existing is not None:
            current_ttl = existing.get("expireAfterSeconds")
            if current_ttl == expire_seconds:
                return
            try:
                await self._db.command(
                    {
                        "collMod": col_name,
                        "index": {
                            "name": "ttl_created_at",
                            "expireAfterSeconds": expire_seconds,
                        },
                    }
                )
                return
            except PyMongoError:
                drop_fn = getattr(col, "drop_index", None)
                if callable(drop_fn):
                    await drop_fn("ttl_created_at")

        await col.create_index(
            [("created_at", ASCENDING)],
            name="ttl_created_at",
            expireAfterSeconds=expire_seconds,
        )

    async def insert_record(self, record: TelemetryRecord) -> bool:
        """Strictly route and idempotently persist one TelemetryRecord into telemetry_logs or telemetry_errors."""
        expected_type = ORIGIN_TO_RECORD_TYPE.get(record.origin)
        if expected_type is None:
            raise ValueError(f"origin fuera del catálogo cerrado: {record.origin!r}")
        if record.record_type != expected_type:
            raise ValueError(
                f"Incoherencia entre record_type={record.record_type!r} y origin={record.origin!r} "
                f"(esperado {expected_type!r})."
            )

        target_col = self.errors_collection if record.record_type == "error" else self.logs_collection
        doc = record.model_dump(mode="python")
        doc["created_at"] = _ensure_utc(record.created_at) or datetime.now(timezone.utc)
        try:
            async with self.write_serializer.write():
                await target_col.insert_one(doc)
            return True
        except DuplicateKeyError:
            return False

    async def get_record_by_id(self, interaction_id: str) -> TelemetryRecord | None:
        """Return a single full TelemetryRecord searching telemetry_logs then telemetry_errors."""
        doc = await self.logs_collection.find_one({"interaction_id": interaction_id})
        if doc is not None:
            return _doc_to_record(doc, default_record_type="log")
        err_doc = await self.errors_collection.find_one({"interaction_id": interaction_id})
        if err_doc is not None:
            return _doc_to_record(err_doc, default_record_type="error")
        return None

    async def get_records_by_ids(
        self,
        interaction_ids: list[str],
        *,
        limit: int = 500,
    ) -> tuple[list[TelemetryRecord], int]:
        """Return deduplicated (records, total_matching) across BOTH collections ordered by created_at DESC."""
        seen: set[str] = set()
        deduped: list[str] = []
        for raw in interaction_ids:
            item = str(raw).strip()
            if item and item not in seen:
                seen.add(item)
                deduped.append(item)
        if not deduped:
            return [], 0

        safe_limit = max(1, int(limit))
        mongo_filter = {"interaction_id": {"$in": deduped}}

        async def _fetch(col: Any, rt: TelemetryRecordType) -> list[TelemetryRecord]:
            docs = await col.find(mongo_filter).sort("created_at", DESCENDING).to_list(length=safe_limit)
            return [_doc_to_record(doc, default_record_type=rt) for doc in docs]

        (log_count, err_count, log_records, err_records) = await asyncio.gather(
            self.logs_collection.count_documents(mongo_filter),
            self.errors_collection.count_documents(mongo_filter),
            _fetch(self.logs_collection, "log"),
            _fetch(self.errors_collection, "error"),
        )

        # Deduplicate defensively across collections by interaction_id
        merged_by_id: dict[str, TelemetryRecord] = {}
        for rec in log_records:
            merged_by_id[rec.interaction_id] = rec
        for rec in err_records:
            merged_by_id.setdefault(rec.interaction_id, rec)

        merged = sorted(
            merged_by_id.values(),
            key=lambda r: _record_sort_key(r.created_at, r.interaction_id),
        )
        total_matching = int(log_count) + int(err_count)
        return merged[:safe_limit], max(total_matching, len(merged))

    async def list_records(
        self,
        filters: TelemetryFilters | None = None,
        *,
        page: int = 1,
        page_size: int = 25,
    ) -> TelemetryListResponse:
        """Return a paginated, descending-ordered list merged across target collection(s)."""
        safe_page = max(1, int(page))
        safe_page_size = max(1, min(100, int(page_size)))
        targets = self._target_collections(filters)
        mongo_filter = build_mongo_filter(filters)
        skip = (safe_page - 1) * safe_page_size

        projection = {
            "_id": 0,
            "interaction_id": 1,
            "created_at": 1,
            "record_type": 1,
            "origin": 1,
            "source": 1,
            "session_key": 1,
            "user_id_hash": 1,
            "query": 1,
            "response": 1,
            "intent": 1,
            "decision": 1,
            "latency_ms": 1,
            "timeout_risk": 1,
            "guardrail_triggered": 1,
            "retrieved_count": 1,
            "executed_tools": 1,
            "query_truncated": 1,
            "response_truncated": 1,
        }

        if len(targets) == 1:
            rt, col = targets[0]
            total = int(await col.count_documents(mongo_filter))
            total_pages = math.ceil(total / safe_page_size) if total > 0 else 0
            cursor = (
                col.find(mongo_filter, projection)
                .sort("created_at", DESCENDING)
                .skip(skip)
                .limit(safe_page_size)
            )
            raw_docs = await cursor.to_list(length=safe_page_size)
            items = [_doc_to_list_item(doc, default_record_type=rt) for doc in raw_docs]
            return TelemetryListResponse(
                items=items,
                total=total,
                page=safe_page,
                page_size=safe_page_size,
                total_pages=total_pages,
            )

        fetch_limit = skip + safe_page_size

        async def _query_one(rt: TelemetryRecordType, col: Any) -> tuple[int, list[TelemetryListItem]]:
            count = int(await col.count_documents(mongo_filter))
            if count == 0:
                return 0, []
            docs = (
                await col.find(mongo_filter, projection)
                .sort("created_at", DESCENDING)
                .limit(fetch_limit)
                .to_list(length=fetch_limit)
            )
            return count, [_doc_to_list_item(doc, default_record_type=rt) for doc in docs]

        results = await asyncio.gather(*(_query_one(rt, col) for rt, col in targets))
        total = sum(count for count, _ in results)
        total_pages = math.ceil(total / safe_page_size) if total > 0 else 0
        merged_items: list[TelemetryListItem] = []
        for _, batch in results:
            merged_items.extend(batch)
        merged_items.sort(key=lambda item: _record_sort_key(item.created_at, item.interaction_id))
        page_items = merged_items[skip : skip + safe_page_size]

        return TelemetryListResponse(
            items=page_items,
            total=total,
            page=safe_page,
            page_size=safe_page_size,
            total_pages=total_pages,
        )

    async def get_summary(self, filters: TelemetryFilters | None = None) -> TelemetrySummary:
        """Calculate exact aggregated KPIs across target collection(s) including log_count, error_count, origin_counts."""
        targets = self._target_collections(filters)
        mongo_filter = build_mongo_filter(filters)

        projection = {
            "_id": 0,
            "record_type": 1,
            "origin": 1,
            "latency_ms": 1,
            "decision": 1,
            "source": 1,
            "timeout_risk": 1,
            "guardrail_triggered": 1,
        }

        async def _fetch_docs(rt: TelemetryRecordType, col: Any) -> list[tuple[TelemetryRecordType, dict[str, Any]]]:
            docs = await col.find(mongo_filter, projection).to_list(length=None)
            return [(rt, doc) for doc in docs]

        batches = await asyncio.gather(*(_fetch_docs(rt, col) for rt, col in targets))
        all_docs = [item for batch in batches for item in batch]

        total = len(all_docs)
        log_count = 0
        error_count = 0
        latencies: list[float] = []
        guardrail_count = 0
        error_fallback_count = 0
        timeout_risk_counts: dict[str, int] = {"ok": 0, "warning": 0, "critical": 0}
        decision_counts: dict[str, int] = {}
        origin_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {}

        for default_rt, doc in all_docs:
            rt = str(doc.get("record_type") or default_rt)
            if rt == "error":
                error_count += 1
            else:
                log_count += 1

            origin = str(
                doc.get("origin")
                or ("error_agent_api" if rt == "error" else "log_interaction")
            )
            origin_counts[origin] = origin_counts.get(origin, 0) + 1

            lat = doc.get("latency_ms")
            if isinstance(lat, (int, float)) and not isinstance(lat, bool):
                latencies.append(float(lat))
            if doc.get("guardrail_triggered"):
                guardrail_count += 1

            decision = str(doc.get("decision") or "unknown")
            decision_counts[decision] = decision_counts.get(decision, 0) + 1
            if rt == "error" or decision in ERROR_FALLBACK_DECISIONS:
                error_fallback_count += 1

            raw_source = doc.get("source")
            if raw_source:
                source = str(raw_source)
                source_counts[source] = source_counts.get(source, 0) + 1

            risk = str(doc.get("timeout_risk") or "ok")
            timeout_risk_counts[risk] = timeout_risk_counts.get(risk, 0) + 1

        avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else None
        p95_latency = _compute_p95(latencies)
        error_rate = round((error_fallback_count / total) * 100.0, 2) if total > 0 else 0.0

        return TelemetrySummary(
            total_interactions=total,
            log_count=log_count,
            error_count=error_count,
            avg_latency_ms=avg_latency,
            p95_latency_ms=p95_latency,
            error_fallback_count=error_fallback_count,
            error_fallback_rate=error_rate,
            guardrail_triggered_count=guardrail_count,
            timeout_risk_counts=timeout_risk_counts,
            decision_counts=decision_counts,
            origin_counts=origin_counts,
            source_counts=source_counts,
        )

    async def export_records(
        self,
        filters: TelemetryFilters | None = None,
        *,
        limit: int = 5000,
    ) -> tuple[list[TelemetryRecord], int, bool]:
        """Return (records, total_matching, truncated) ordered by created_at DESC across target collection(s)."""
        safe_limit = max(1, int(limit))
        targets = self._target_collections(filters)
        mongo_filter = build_mongo_filter(filters)

        async def _export_one(rt: TelemetryRecordType, col: Any) -> tuple[int, list[TelemetryRecord]]:
            count = int(await col.count_documents(mongo_filter))
            if count == 0:
                return 0, []
            docs = (
                await col.find(mongo_filter)
                .sort("created_at", DESCENDING)
                .limit(safe_limit)
                .to_list(length=safe_limit)
            )
            return count, [_doc_to_record(doc, default_record_type=rt) for doc in docs]

        results = await asyncio.gather(*(_export_one(rt, col) for rt, col in targets))
        total_matching = sum(count for count, _ in results)
        if total_matching == 0:
            return [], 0, False

        merged: list[TelemetryRecord] = []
        for _, batch in results:
            merged.extend(batch)
        merged.sort(key=lambda r: _record_sort_key(r.created_at, r.interaction_id))
        records = merged[:safe_limit]
        truncated = total_matching > safe_limit
        return records, total_matching, truncated

    def close(self) -> None:
        if self._owns_client and hasattr(self._client, "close"):
            self._client.close()
