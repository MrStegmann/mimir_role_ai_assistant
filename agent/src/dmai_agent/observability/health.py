"""Parallel component health checker with per-component timeout and sanitized generic reason codes (US3)."""

from __future__ import annotations

import asyncio
from typing import Any

from pymongo.errors import PyMongoError

from dmai_agent.api.schemas import (
    ComponentHealth,
    HealthComponentsMap,
    HealthResponse,
)


class HealthChecker:
    """Evaluates the 4 critical components (model, storage, database, vector) in parallel with per-component timeout."""

    def __init__(
        self,
        llm_client: Any,
        persistence: Any,
        qdrant_client: Any,
        collection_name: str,
        component_timeout_seconds: float = 2.0,
        storage_collection: Any | None = None,
        fallback_model_id: str = "",
        fallback_quantization: str = "ollama",
        fallback_model_loaded: bool | None = None,
    ) -> None:
        if component_timeout_seconds <= 0:
            raise ValueError("component_timeout_seconds debe ser > 0.")
        self.llm_client = llm_client
        self.persistence = persistence
        self.qdrant_client = qdrant_client
        self.collection_name = collection_name
        self.component_timeout_seconds = float(component_timeout_seconds)
        self.storage_collection = storage_collection
        self.fallback_model_id = fallback_model_id
        self.fallback_quantization = fallback_quantization
        self.fallback_model_loaded = fallback_model_loaded

    async def _check_model_inner(self) -> ComponentHealth:
        check_health_fn = getattr(self.llm_client, "check_health", None)
        if callable(check_health_fn):
            healthy = await check_health_fn(timeout_seconds=self.component_timeout_seconds)
            if healthy:
                return ComponentHealth(status="healthy", reason="ok")
            return ComponentHealth(status="unhealthy", reason="unreachable")

        if hasattr(self.llm_client, "is_loaded"):
            loaded = bool(getattr(self.llm_client, "is_loaded"))
        elif self.fallback_model_loaded is not None:
            loaded = bool(self.fallback_model_loaded)
        else:
            loaded = False
        if loaded:
            return ComponentHealth(status="healthy", reason="ok")
        return ComponentHealth(status="unhealthy", reason="not_loaded")

    def _resolve_documents_collection(self) -> Any | None:
        if self.storage_collection is not None:
            return self.storage_collection
        db = getattr(self.persistence, "_db", None)
        if db is not None:
            try:
                return db["documents"]
            except Exception:
                return None
        return None

    async def _check_storage_inner(self) -> ComponentHealth:
        docs_col = self._resolve_documents_collection()
        if docs_col is None or not hasattr(docs_col, "find_one"):
            return ComponentHealth(status="unhealthy", reason="unreachable")
        await docs_col.find_one({})
        return ComponentHealth(status="healthy", reason="ok")

    async def _check_database_inner(self) -> ComponentHealth:
        if self.persistence is None or not hasattr(self.persistence, "ping"):
            return ComponentHealth(status="unhealthy", reason="unreachable")
        ping_ok = await self.persistence.ping()
        if not ping_ok:
            return ComponentHealth(status="unhealthy", reason="unreachable")

        db = getattr(self.persistence, "_db", None)
        if db is not None:
            for col_name in ("users", "sessions", "character_sessions"):
                try:
                    col = db[col_name]
                except Exception:
                    continue
                if hasattr(col, "estimated_document_count"):
                    await col.estimated_document_count()
                elif hasattr(col, "find_one"):
                    await col.find_one({})
        return ComponentHealth(status="healthy", reason="ok")

    def _inspect_qdrant_sync(self) -> ComponentHealth:
        if self.qdrant_client is None or not hasattr(self.qdrant_client, "get_collections"):
            return ComponentHealth(status="unhealthy", reason="unreachable")
        response = self.qdrant_client.get_collections()
        collections = getattr(response, "collections", None)
        if collections is None and isinstance(response, (list, tuple, set)):
            collections = response
        if collections is None:
            return ComponentHealth(status="unhealthy", reason="error")
        names = {
            item if isinstance(item, str) else getattr(item, "name", None)
            for item in collections
        }
        if self.collection_name not in names:
            return ComponentHealth(status="unhealthy", reason="collection_missing")
        return ComponentHealth(status="healthy", reason="ok")

    async def _check_vector_inner(self) -> ComponentHealth:
        return await asyncio.to_thread(self._inspect_qdrant_sync)

    async def _run_with_timeout(self, coro: Any, *, default_exc_reason: str = "unreachable") -> ComponentHealth:
        try:
            return await asyncio.wait_for(coro, timeout=self.component_timeout_seconds)
        except asyncio.TimeoutError:
            return ComponentHealth(status="unhealthy", reason="timeout")
        except PyMongoError:
            return ComponentHealth(status="unhealthy", reason="unreachable")
        except (ConnectionError, OSError):
            return ComponentHealth(status="unhealthy", reason="unreachable")
        except Exception:
            return ComponentHealth(status="unhealthy", reason=default_exc_reason)  # type: ignore[arg-type]

    async def check(self) -> HealthResponse:
        """Run all 4 component health checks in parallel and assemble a sanitized HealthResponse."""
        model_health, storage_health, database_health, vector_health = await asyncio.gather(
            self._run_with_timeout(self._check_model_inner(), default_exc_reason="error"),
            self._run_with_timeout(self._check_storage_inner(), default_exc_reason="unreachable"),
            self._run_with_timeout(self._check_database_inner(), default_exc_reason="unreachable"),
            self._run_with_timeout(self._check_vector_inner(), default_exc_reason="unreachable"),
        )

        all_healthy = (
            model_health.status == "healthy"
            and storage_health.status == "healthy"
            and database_health.status == "healthy"
            and vector_health.status == "healthy"
        )
        overall_status = "ok" if all_healthy else "unavailable"

        model_id = str(getattr(self.llm_client, "model_id", self.fallback_model_id))
        quant_active = str(
            getattr(self.llm_client, "quantization_active", self.fallback_quantization)
        )

        return HealthResponse(
            status=overall_status,
            model_loaded=(model_health.status == "healthy"),
            model_id=model_id,
            quantization_active=quant_active,
            qdrant_connected=(vector_health.status == "healthy"),
            mongodb_connected=(
                storage_health.status == "healthy" and database_health.status == "healthy"
            ),
            components=HealthComponentsMap(
                model=model_health,
                storage=storage_health,
                database=database_health,
                vector=vector_health,
            ),
        )
