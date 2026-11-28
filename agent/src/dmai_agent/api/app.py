"""FastAPI application with single-load lifespan and player-only endpoints (/health, /agent/*)."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from qdrant_client import QdrantClient

from dmai_agent.api.admin_auth import AdminAuthService, router as admin_auth_router
from dmai_agent.api.admin_chat import router as admin_chat_router
from dmai_agent.api.admin_documents import router as admin_documents_router
from dmai_agent.api.schemas import (
    AgentQueryRequest,
    AgentQueryResponse,
    CharacterSheetResponse,
    HealthResponse,
    LivenessResponse,
)
from dmai_agent.concurrency.inference_gate import InferenceGate
from dmai_agent.concurrency.write_serializer import WriteSerializer
from dmai_agent.config import Settings, get_settings
from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.llm.chat_model import LLMClient, LocalLLMClient
from dmai_agent.llm.loader import LoadedModelHandle, load_local_model, resolve_quantization_and_device
from dmai_agent.observability.health import HealthChecker
from dmai_agent.observability.logging_setup import configure_logging
from dmai_agent.persistence.admin_store import AdminStore
from dmai_agent.persistence.mongo_store import MongoPersistenceService
from dmai_agent.persistence.schemas import SESSION_KEY_PATTERN, compute_next_suggested_step
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.embeddings import BgeM3EmbeddingProvider
from dmai_agent.rag.qdrant_store import QdrantCorpusStore, build_qdrant_client
from dmai_agent.rag.retriever import HybridRetriever
from dmai_agent.rag.sync_service import CorpusSyncService


class DeferredLocalLLMClient:
    """Single-load LLMClient wrapper that warms up the local model in a background worker thread."""

    def __init__(
        self,
        settings: Settings,
        loader_fn: Callable[[Settings], LoadedModelHandle] = load_local_model,
        client_factory: Callable[[LoadedModelHandle, int], LLMClient] | None = None,
    ) -> None:
        self._settings = settings
        self._loader_fn = loader_fn
        self._client_factory = client_factory or (
            lambda handle, max_tokens: LocalLLMClient(
                handle=handle,
                max_new_tokens=max_tokens,
                max_time=settings.llm_generation_timeout_seconds,
            )
        )
        quant_initial, _, _ = resolve_quantization_and_device(
            settings.llm_quantization,
            settings.llm_device,
        )
        self.model_id: str = settings.llm_model_id
        self.quantization_active: str = quant_initial
        self._delegate: LLMClient | None = None
        self._load_lock = asyncio.Lock()
        self._closed = False

    @property
    def is_loaded(self) -> bool:
        if self._closed or self._delegate is None:
            return False
        return bool(getattr(self._delegate, "is_loaded", True))

    def _load_sync(self) -> LLMClient:
        handle = self._loader_fn(self._settings)
        self.model_id = handle.model_id
        self.quantization_active = handle.quantization_active
        return self._client_factory(handle, self._settings.llm_max_new_tokens)

    async def ensure_loaded(self) -> LLMClient:
        """Load the underlying local model once in a background thread under an asyncio.Lock."""
        if self._closed:
            raise RuntimeError("DeferredLocalLLMClient ya fue cerrado.")
        if self._delegate is not None:
            return self._delegate
        async with self._load_lock:
            if self._closed:
                raise RuntimeError("DeferredLocalLLMClient ya fue cerrado.")
            if self._delegate is None:
                client = await asyncio.to_thread(self._load_sync)
                if self._closed:
                    client.close()
                    raise RuntimeError("DeferredLocalLLMClient ya fue cerrado.")
                self._delegate = client
            return self._delegate

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Wait for single-load model initialization if needed, then generate deterministically."""
        client = await self.ensure_loaded()
        return await client.generate(system_prompt=system_prompt, user_prompt=user_prompt)

    def close(self) -> None:
        """Mark closed and release underlying delegate if already loaded."""
        if self._closed:
            return
        self._closed = True
        if self._delegate is not None:
            self._delegate.close()
            self._delegate = None


@dataclass
class AgentRuntime:
    """Container stored in app.state.runtime holding single-load resources for the FastAPI service."""

    settings: Settings
    qdrant_client: Any
    retriever: Any
    llm_client: LLMClient
    persistence: MongoPersistenceService
    workflow: AgentWorkflow
    model_id: str
    quantization_active: str
    model_loaded: bool = True
    admin_store: AdminStore | None = None
    admin_auth: AdminAuthService | None = None
    corpus_sync: CorpusSyncService | None = None
    inference_gate: InferenceGate | None = None
    write_serializer: WriteSerializer | None = None
    _warmup_task: asyncio.Task[None] | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.inference_gate is None:
            self.inference_gate = InferenceGate(
                max_concurrency=self.settings.inference_max_concurrency,
                queue_timeout_seconds=self.settings.inference_queue_timeout_seconds,
            )
        if self.write_serializer is None:
            self.write_serializer = getattr(self.persistence, "write_serializer", None) or WriteSerializer()
        if hasattr(self.persistence, "write_serializer"):
            self.persistence.write_serializer = self.write_serializer
        if hasattr(self.workflow, "inference_gate"):
            self.workflow.inference_gate = self.inference_gate

        shared_mongo_client = getattr(self.persistence, "_client", None)
        if self.admin_store is None:
            self.admin_store = AdminStore(
                uri=self.settings.mongo_uri,
                db_name=self.settings.mongodb_db,
                client=shared_mongo_client,
                write_serializer=self.write_serializer,
            )
        elif hasattr(self.admin_store, "write_serializer"):
            self.admin_store.write_serializer = self.write_serializer
        if self.admin_auth is None:
            self.admin_auth = AdminAuthService(settings=self.settings)
        if self.corpus_sync is None:
            store = getattr(self.retriever, "store", None) or QdrantCorpusStore(
                client=self.qdrant_client,
                collection_name=self.settings.qdrant_collection,
            )
            embedding_provider = getattr(self.retriever, "embedding_provider", None)
            registry = DocumentRegistry(
                uri=self.settings.mongo_uri,
                db_name=self.settings.mongodb_db,
                client=shared_mongo_client,
                write_serializer=self.write_serializer,
            )
            self.corpus_sync = CorpusSyncService(
                store=store,
                registry=registry,
                embedding_provider=embedding_provider,
                batch_size=self.settings.qdrant_upsert_batch_size,
            )
        elif hasattr(self.corpus_sync, "registry") and hasattr(
            self.corpus_sync.registry, "write_serializer"
        ):
            self.corpus_sync.registry.write_serializer = self.write_serializer

    async def _run_warmup(self) -> None:
        ensure_fn = getattr(self.llm_client, "ensure_loaded", None)
        if not callable(ensure_fn):
            return
        try:
            await ensure_fn()
            self.model_loaded = bool(getattr(self.llm_client, "is_loaded", True))
            self.model_id = str(getattr(self.llm_client, "model_id", self.model_id))
            self.quantization_active = str(
                getattr(self.llm_client, "quantization_active", self.quantization_active)
            )
            logger.info(
                "Carga en segundo plano del modelo local completada",
                model_id=self.model_id,
                quantization=self.quantization_active,
            )
        except asyncio.CancelledError:
            logger.info("Carga en segundo plano del modelo local cancelada por cierre de lifespan.")
            raise
        except Exception as exc:
            self.model_loaded = False
            logger.error(f"Error durante la carga en segundo plano del modelo local: {exc}")

    def start_background_warmup(self) -> None:
        """Start background LLM loading if llm_client supports deferred warmup."""
        if callable(getattr(self.llm_client, "ensure_loaded", None)) and self._warmup_task is None:
            self._warmup_task = asyncio.create_task(self._run_warmup())

    async def aclose(self) -> None:
        """Cancel any in-flight warmup task and cleanly release resources."""
        if self._warmup_task is not None and not self._warmup_task.done():
            self._warmup_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await self._warmup_task
        self._warmup_task = None
        self.close()

    def close(self) -> None:
        """Cleanly release LLM, MongoDB, and Qdrant resources on shutdown."""
        try:
            self.llm_client.close()
        finally:
            self.model_loaded = False
            try:
                self.persistence.close()
            except Exception:
                pass
            try:
                if hasattr(self.qdrant_client, "close"):
                    self.qdrant_client.close()
            except Exception:
                pass


def build_default_runtime(settings: Settings) -> AgentRuntime:
    """Initialize Qdrant, deferred single-load LocalLLMClient, MongoPersistenceService, and AgentWorkflow."""
    qdrant_client = build_qdrant_client(
        qdrant_uri=settings.qdrant_uri,
        qdrant_api=settings.qdrant_api,
    )
    store = QdrantCorpusStore(client=qdrant_client, collection_name=settings.qdrant_collection)
    embedding_provider = BgeM3EmbeddingProvider(
        model_name=settings.embedding_model_name,
        device=settings.embedding_device,
    )
    threshold = settings.rag_score_threshold
    retriever = HybridRetriever(
        store=store,
        embedding_provider=embedding_provider,
        default_top_k=settings.rag_top_k,
        default_score_threshold=threshold,
    )

    llm_client = DeferredLocalLLMClient(settings=settings)
    write_serializer = WriteSerializer()
    inference_gate = InferenceGate(
        max_concurrency=settings.inference_max_concurrency,
        queue_timeout_seconds=settings.inference_queue_timeout_seconds,
    )

    persistence = MongoPersistenceService(
        uri=settings.mongo_uri,
        db_name=settings.mongodb_db,
        write_serializer=write_serializer,
    )

    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm_client,
        persistence=persistence,
        score_threshold=threshold,
        top_k=settings.rag_top_k,
        session_history_window=settings.session_history_window,
        generation_timeout_seconds=settings.llm_generation_timeout_seconds + 10.0,
        llm_generation_timeout_seconds=settings.llm_generation_timeout_seconds,
        context_max_chars=settings.rag_context_max_chars,
        inference_gate=inference_gate,
    )

    admin_store = AdminStore(
        uri=settings.mongo_uri,
        db_name=settings.mongodb_db,
        client=persistence._client,
        write_serializer=write_serializer,
    )
    admin_auth = AdminAuthService(settings=settings)
    registry = DocumentRegistry(
        uri=settings.mongo_uri,
        db_name=settings.mongodb_db,
        client=persistence._client,
        write_serializer=write_serializer,
    )
    corpus_sync = CorpusSyncService(
        store=store,
        registry=registry,
        embedding_provider=embedding_provider,
        batch_size=settings.qdrant_upsert_batch_size,
    )

    return AgentRuntime(
        settings=settings,
        qdrant_client=qdrant_client,
        retriever=retriever,
        llm_client=llm_client,
        persistence=persistence,
        workflow=workflow,
        model_id=llm_client.model_id,
        quantization_active=llm_client.quantization_active,
        model_loaded=llm_client.is_loaded,
        admin_store=admin_store,
        admin_auth=admin_auth,
        corpus_sync=corpus_sync,
        inference_gate=inference_gate,
        write_serializer=write_serializer,
    )


def create_app(
    settings: Settings | None = None,
    runtime_factory: Callable[[Settings], AgentRuntime] | None = None,
) -> FastAPI:
    """Create FastAPI app with single-load lifespan and uniform player endpoints."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    factory = runtime_factory or build_default_runtime

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(cfg.log_level)
        logger.info("Iniciando lifespan de api-agent (carga única de recursos)...")
        runtime = factory(cfg)
        app.state.runtime = runtime
        await runtime.persistence.ensure_indexes()
        if runtime.admin_store is not None:
            await runtime.admin_store.ensure_indexes()
        if runtime.corpus_sync is not None:
            await runtime.corpus_sync.registry.ensure_indexes()
        if runtime.admin_auth is not None and runtime.admin_store is not None:
            await runtime.admin_auth.sync_admin_user(runtime.admin_store)
        runtime.start_background_warmup()
        try:
            yield
        finally:
            logger.info("Cerrando lifespan de api-agent y liberando recursos...")
            await runtime.aclose()

    application = FastAPI(
        title="DMAI — Agente Conversacional RAG Tool-First",
        version="0.4.0",
        description="Servicio conversacional con guardrails anti-alucinación, creación guiada de personajes y Backoffice Admin.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.backoffice_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(admin_auth_router)
    application.include_router(admin_documents_router)
    application.include_router(admin_chat_router)

    @application.get("/health/live", response_model=LivenessResponse)
    async def get_health_live() -> LivenessResponse:
        """Immediate liveness probe for Docker Compose container healthcheck."""
        return LivenessResponse(status="alive")

    @application.get(
        "/health",
        response_model=HealthResponse,
        responses={503: {"model": HealthResponse}},
    )
    async def get_health(request: Request) -> JSONResponse:
        """Non-blocking readiness check per component (200 if all 4 healthy, 503 if any unhealthy)."""
        runtime: AgentRuntime = request.app.state.runtime
        storage_col = None
        if runtime.corpus_sync is not None and hasattr(runtime.corpus_sync, "registry"):
            storage_col = getattr(runtime.corpus_sync.registry, "collection", None)

        checker = HealthChecker(
            llm_client=runtime.llm_client,
            persistence=runtime.persistence,
            qdrant_client=runtime.qdrant_client,
            collection_name=runtime.settings.qdrant_collection,
            component_timeout_seconds=runtime.settings.health_component_timeout_seconds,
            storage_collection=storage_col,
            fallback_model_id=runtime.model_id,
            fallback_quantization=runtime.quantization_active,
            fallback_model_loaded=runtime.model_loaded,
        )
        report = await checker.check()
        http_status = 200 if report.status == "ok" else 503
        return JSONResponse(
            status_code=http_status,
            content=report.model_dump(mode="json"),
        )

    @application.post("/agent/query", response_model=AgentQueryResponse)
    async def post_agent_query(
        payload: AgentQueryRequest,
        request: Request,
    ) -> AgentQueryResponse:
        """Process a player query through the deterministic Tool-First LangGraph workflow."""
        runtime: AgentRuntime = request.app.state.runtime
        state = await runtime.workflow.ainvoke(
            session_key=payload.session_key,
            query=payload.query,
        )
        sheet = state.get("character_sheet")
        next_step = state.get("next_suggested_step")
        if sheet is not None and next_step is None:
            next_step = compute_next_suggested_step(sheet)

        return AgentQueryResponse(
            session_key=payload.session_key,
            response=state.get("response", ""),
            intent=state.get("intent", "rules_query"),
            decision=state.get("decision", "no_data_cutoff"),
            sources=list(state.get("sources", [])),
            max_score=state.get("max_score"),
            llm_invoked=bool(state.get("llm_invoked", False)),
            persistence_available=bool(state.get("persistence_available", True)),
            character_sheet=sheet,
            next_suggested_step=next_step,
        )

    @application.get(
        "/agent/sessions/{session_key}/character",
        response_model=CharacterSheetResponse,
    )
    async def get_session_character(
        session_key: str,
        request: Request,
    ) -> CharacterSheetResponse:
        """Read-only retrieval of the active 1:1 character sheet and next suggested step for a session."""
        cleaned_key = session_key.strip()
        if not SESSION_KEY_PATTERN.match(cleaned_key):
            raise HTTPException(
                status_code=422,
                detail="session_key inválido. Use discord:thread:<id>, discord:dm:<id> o admin:<session_id>.",
            )

        runtime: AgentRuntime = request.app.state.runtime
        sheet, persistence_ok = await runtime.persistence.get_active_character(cleaned_key)
        if not persistence_ok:
            raise HTTPException(
                status_code=503,
                detail="El almacenamiento de sesiones y fichas de personaje no está disponible temporalmente.",
            )
        if sheet is None:
            raise HTTPException(
                status_code=404,
                detail=f"No existe ficha de personaje activa para la sesión '{cleaned_key}'.",
            )

        return CharacterSheetResponse(
            session_key=cleaned_key,
            character_sheet=sheet,
            next_suggested_step=compute_next_suggested_step(sheet),
            persistence_available=persistence_ok,
        )

    return application


app = create_app()
