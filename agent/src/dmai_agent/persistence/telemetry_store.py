"""MongoDB persistence repository for LLM interaction telemetry (interaction_telemetry)."""

from __future__ import annotations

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
    TelemetryListItem,
    TelemetryListResponse,
    TelemetryRecord,
    TelemetrySummary,
)
from dmai_agent.concurrency.write_serializer import WriteSerializer

COLLECTION_NAME = "interaction_telemetry"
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


@dataclass(frozen=True)
class TelemetryFilters:
    """Validated filter parameters shared by summary, list, and export queries."""

    from_date: datetime | None = None
    to_date: datetime | None = None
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


def _doc_to_record(doc: dict[str, Any]) -> TelemetryRecord:
    cleaned = {k: v for k, v in doc.items() if k != "_id"}
    if isinstance(cleaned.get("created_at"), datetime):
        cleaned["created_at"] = _ensure_utc(cleaned["created_at"])
    return TelemetryRecord.model_validate(cleaned)


def _doc_to_list_item(doc: dict[str, Any]) -> TelemetryListItem:
    created_at = doc.get("created_at")
    if isinstance(created_at, datetime):
        created_at = _ensure_utc(created_at)
    return TelemetryListItem(
        interaction_id=str(doc["interaction_id"]),
        created_at=created_at,
        source=doc["source"],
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
    latencies: list[float] = []
    guardrail_count = 0
    error_count = 0
    timeout_risk_counts: dict[str, int] = {"ok": 0, "warning": 0, "critical": 0}
    decision_counts: dict[str, int] = {}
    source_counts: dict[str, int] = {}

    for rec in records:
        if rec.latency_ms is not None and not isinstance(rec.latency_ms, bool):
            latencies.append(float(rec.latency_ms))
        if rec.guardrail_triggered:
            guardrail_count += 1
        decision = str(rec.decision or "unknown")
        decision_counts[decision] = decision_counts.get(decision, 0) + 1
        if decision in ERROR_FALLBACK_DECISIONS:
            error_count += 1
        source = str(rec.source or "discord")
        source_counts[source] = source_counts.get(source, 0) + 1
        risk = str(rec.timeout_risk or "ok")
        timeout_risk_counts[risk] = timeout_risk_counts.get(risk, 0) + 1

    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else None
    p95_latency = _compute_p95(latencies)
    error_rate = round((error_count / total) * 100.0, 2) if total > 0 else 0.0

    return TelemetrySummary(
        total_interactions=total,
        avg_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        error_fallback_count=error_count,
        error_fallback_rate=error_rate,
        guardrail_triggered_count=guardrail_count,
        timeout_risk_counts=timeout_risk_counts,
        decision_counts=decision_counts,
        source_counts=source_counts,
    )


class TelemetryStore:
    """Async MongoDB repository over 'interaction_telemetry' via motor."""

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
        resolved_db = (db_name or "dmai_characters").strip() or "dmai_characters"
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
        self.collection = self._db[COLLECTION_NAME]
        self._indexes_ensured = False

    async def ensure_indexes(self) -> bool:
        """Idempotently create required indexes and sync ttl_created_at expireAfterSeconds."""
        expire_seconds = self.retention_days * 86400
        try:
            await self.collection.create_index(
                [("interaction_id", ASCENDING)],
                unique=True,
                name="uq_interaction_id",
            )
            await self._ensure_ttl_index(expire_seconds)
            await self.collection.create_index(
                [("created_at", DESCENDING)],
                name="idx_created_at_desc",
            )
            await self.collection.create_index(
                [("source", ASCENDING), ("created_at", DESCENDING)],
                name="idx_source_created_at",
            )
            await self.collection.create_index(
                [("decision", ASCENDING), ("created_at", DESCENDING)],
                name="idx_decision_created_at",
            )
            await self.collection.create_index(
                [("timeout_risk", ASCENDING), ("created_at", DESCENDING)],
                name="idx_timeout_risk_created_at",
            )
            await self.collection.create_index(
                [("guardrail_triggered", ASCENDING), ("created_at", DESCENDING)],
                name="idx_guardrail_created_at",
            )
            self._indexes_ensured = True
            return True
        except PyMongoError as exc:
            logger.warning(f"No se pudieron crear índices de telemetría en MongoDB: {type(exc).__name__}")
            return False

    async def _ensure_ttl_index(self, expire_seconds: int) -> None:
        index_info: dict[str, Any] = {}
        index_info_fn = getattr(self.collection, "index_information", None)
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
                        "collMod": COLLECTION_NAME,
                        "index": {
                            "name": "ttl_created_at",
                            "expireAfterSeconds": expire_seconds,
                        },
                    }
                )
                return
            except PyMongoError:
                # Fallback: recreate index if collMod is unavailable
                drop_fn = getattr(self.collection, "drop_index", None)
                if callable(drop_fn):
                    await drop_fn("ttl_created_at")

        await self.collection.create_index(
            [("created_at", ASCENDING)],
            name="ttl_created_at",
            expireAfterSeconds=expire_seconds,
        )

    async def insert_record(self, record: TelemetryRecord) -> bool:
        """Idempotently persist one TelemetryRecord; duplicates are safely ignored."""
        doc = record.model_dump(mode="python")
        doc["created_at"] = _ensure_utc(record.created_at) or datetime.now(timezone.utc)
        try:
            async with self.write_serializer.write():
                await self.collection.insert_one(doc)
            return True
        except DuplicateKeyError:
            return False

    async def get_record_by_id(self, interaction_id: str) -> TelemetryRecord | None:
        """Return a single full TelemetryRecord by interaction_id or None."""
        doc = await self.collection.find_one({"interaction_id": interaction_id})
        if doc is None:
            return None
        return _doc_to_record(doc)

    async def get_records_by_ids(
        self,
        interaction_ids: list[str],
        *,
        limit: int = 500,
    ) -> tuple[list[TelemetryRecord], int]:
        """Return (records, total_matching) for deduplicated interaction_ids ordered by created_at DESC."""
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
        total_matching = int(await self.collection.count_documents(mongo_filter))
        if total_matching == 0:
            return [], 0

        cursor = (
            self.collection.find(mongo_filter)
            .sort("created_at", DESCENDING)
            .limit(safe_limit)
        )
        raw_docs = await cursor.to_list(length=safe_limit)
        records = [_doc_to_record(doc) for doc in raw_docs]
        return records, total_matching

    async def list_records(
        self,
        filters: TelemetryFilters | None = None,
        *,
        page: int = 1,
        page_size: int = 25,
    ) -> TelemetryListResponse:
        """Return a paginated, descending-ordered list of compact TelemetryListItems."""
        safe_page = max(1, int(page))
        safe_page_size = max(1, min(100, int(page_size)))
        mongo_filter = build_mongo_filter(filters)

        total = int(await self.collection.count_documents(mongo_filter))
        total_pages = math.ceil(total / safe_page_size) if total > 0 else 0
        skip = (safe_page - 1) * safe_page_size

        projection = {
            "_id": 0,
            "interaction_id": 1,
            "created_at": 1,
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
        cursor = (
            self.collection.find(mongo_filter, projection)
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(safe_page_size)
        )
        raw_docs = await cursor.to_list(length=safe_page_size)
        items = [_doc_to_list_item(doc) for doc in raw_docs]

        return TelemetryListResponse(
            items=items,
            total=total,
            page=safe_page,
            page_size=safe_page_size,
            total_pages=total_pages,
        )

    async def get_summary(self, filters: TelemetryFilters | None = None) -> TelemetrySummary:
        """Calculate aggregated KPIs using $facet with $percentile and Python fallback."""
        mongo_filter = build_mongo_filter(filters)

        pipeline: list[dict[str, Any]] = [
            {"$match": mongo_filter},
            {
                "$facet": {
                    "stats": [
                        {
                            "$group": {
                                "_id": None,
                                "total_interactions": {"$sum": 1},
                                "avg_latency_ms": {"$avg": "$latency_ms"},
                                "guardrail_triggered_count": {
                                    "$sum": {"$cond": [{"$eq": ["$guardrail_triggered", True]}, 1, 0]}
                                },
                                "error_fallback_count": {
                                    "$sum": {
                                        "$cond": [
                                            {"$in": ["$decision", list(ERROR_FALLBACK_DECISIONS)]},
                                            1,
                                            0,
                                        ]
                                    }
                                },
                            }
                        }
                    ],
                    "timeout_risk": [
                        {"$group": {"_id": "$timeout_risk", "count": {"$sum": 1}}}
                    ],
                    "decisions": [
                        {"$group": {"_id": "$decision", "count": {"$sum": 1}}}
                    ],
                    "sources": [
                        {"$group": {"_id": "$source", "count": {"$sum": 1}}}
                    ],
                    "p95": [
                        {"$match": {"latency_ms": {"$ne": None}}},
                        {
                            "$group": {
                                "_id": None,
                                "p95": {
                                    "$percentile": {
                                        "input": "$latency_ms",
                                        "p": [0.95],
                                        "method": "approximate",
                                    }
                                },
                            }
                        },
                    ],
                }
            },
        ]

        try:
            agg_cursor = self.collection.aggregate(pipeline)
            results = await agg_cursor.to_list(length=1)
            facet = results[0] if results else {}
            stats_list = facet.get("stats") or []
            stats = stats_list[0] if stats_list else {}
            total = int(stats.get("total_interactions") or 0)
            avg_raw = stats.get("avg_latency_ms")
            avg_latency = round(float(avg_raw), 2) if avg_raw is not None else None
            guardrail_count = int(stats.get("guardrail_triggered_count") or 0)
            error_count = int(stats.get("error_fallback_count") or 0)

            timeout_risk_counts = {"ok": 0, "warning": 0, "critical": 0}
            for row in facet.get("timeout_risk") or []:
                key = str(row.get("_id") or "ok")
                timeout_risk_counts[key] = int(row.get("count") or 0)

            decision_counts = {
                str(row.get("_id")): int(row.get("count") or 0)
                for row in facet.get("decisions") or []
                if row.get("_id") is not None
            }
            source_counts = {
                str(row.get("_id")): int(row.get("count") or 0)
                for row in facet.get("sources") or []
                if row.get("_id") is not None
            }

            p95_latency: float | None = None
            p95_rows = facet.get("p95") or []
            if p95_rows and isinstance(p95_rows[0].get("p95"), list) and p95_rows[0]["p95"]:
                raw_p95 = p95_rows[0]["p95"][0]
                if raw_p95 is not None:
                    p95_latency = round(float(raw_p95), 2)

            error_rate = round((error_count / total) * 100.0, 2) if total > 0 else 0.0
            return TelemetrySummary(
                total_interactions=total,
                avg_latency_ms=avg_latency,
                p95_latency_ms=p95_latency,
                error_fallback_count=error_count,
                error_fallback_rate=error_rate,
                guardrail_triggered_count=guardrail_count,
                timeout_risk_counts=timeout_risk_counts,
                decision_counts=decision_counts,
                source_counts=source_counts,
            )
        except Exception:
            # Fallback for MongoDB < 7.0 (no $percentile) or in-memory test doubles
            return await self._get_summary_python_fallback(mongo_filter)

    async def _get_summary_python_fallback(self, mongo_filter: dict[str, Any]) -> TelemetrySummary:
        projection = {
            "_id": 0,
            "latency_ms": 1,
            "decision": 1,
            "source": 1,
            "timeout_risk": 1,
            "guardrail_triggered": 1,
        }
        docs = await self.collection.find(mongo_filter, projection).to_list(length=None)
        total = len(docs)
        latencies: list[float] = []
        guardrail_count = 0
        error_count = 0
        timeout_risk_counts = {"ok": 0, "warning": 0, "critical": 0}
        decision_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {}

        for doc in docs:
            lat = doc.get("latency_ms")
            if isinstance(lat, (int, float)) and not isinstance(lat, bool):
                latencies.append(float(lat))
            if doc.get("guardrail_triggered"):
                guardrail_count += 1
            decision = str(doc.get("decision") or "unknown")
            decision_counts[decision] = decision_counts.get(decision, 0) + 1
            if decision in ERROR_FALLBACK_DECISIONS:
                error_count += 1
            source = str(doc.get("source") or "discord")
            source_counts[source] = source_counts.get(source, 0) + 1
            risk = str(doc.get("timeout_risk") or "ok")
            timeout_risk_counts[risk] = timeout_risk_counts.get(risk, 0) + 1

        avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else None
        p95_latency = _compute_p95(latencies)
        error_rate = round((error_count / total) * 100.0, 2) if total > 0 else 0.0

        return TelemetrySummary(
            total_interactions=total,
            avg_latency_ms=avg_latency,
            p95_latency_ms=p95_latency,
            error_fallback_count=error_count,
            error_fallback_rate=error_rate,
            guardrail_triggered_count=guardrail_count,
            timeout_risk_counts=timeout_risk_counts,
            decision_counts=decision_counts,
            source_counts=source_counts,
        )

    async def export_records(
        self,
        filters: TelemetryFilters | None = None,
        *,
        limit: int = 5000,
    ) -> tuple[list[TelemetryRecord], int, bool]:
        """Return (records, total_matching, truncated) ordered by created_at DESC."""
        safe_limit = max(1, int(limit))
        mongo_filter = build_mongo_filter(filters)
        total_matching = int(await self.collection.count_documents(mongo_filter))
        if total_matching == 0:
            return [], 0, False

        cursor = (
            self.collection.find(mongo_filter)
            .sort("created_at", DESCENDING)
            .limit(safe_limit)
        )
        raw_docs = await cursor.to_list(length=safe_limit)
        records = [_doc_to_record(doc) for doc in raw_docs]
        truncated = total_matching > safe_limit
        return records, total_matching, truncated

    def close(self) -> None:
        if self._owns_client and hasattr(self._client, "close"):
            self._client.close()
