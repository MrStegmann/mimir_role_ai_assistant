"""FastAPI application with single-load lifespan and player-only endpoints (/health, /agent/*)."""

from __future__ import annotations

import asyncio
import hmac
import time
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Any, AsyncIterator, Callable

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from qdrant_client import QdrantClient

from dmai_agent.api.admin_auth import AdminAuthService, router as admin_auth_router
from dmai_agent.api.admin_chat import router as admin_chat_router
from dmai_agent.api.admin_documents import router as admin_documents_router
from dmai_agent.api.admin_telemetry import router as admin_telemetry_router
from dmai_agent.api.telemetry_ingest import router as telemetry_ingest_router
from dmai_agent.api.schemas import (
    AgentQueryRequest,
    AgentQueryResponse,
    CampaignCreateRequest,
    CampaignUpdateRequest,
    CharacterSheetResponse,
    GuardedContextRequest,
    GuardedContextResponse,
    HealthResponse,
    HistorySearchRequest,
    LivenessResponse,
    SavedNoteCreateRequest,
)
from dmai_agent.concurrency.inference_gate import InferenceGate
from dmai_agent.concurrency.write_serializer import WriteSerializer
from dmai_agent.config import Settings, get_settings
from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.graph.rules_rag import build_rules_rag_subgraph
from dmai_agent.llm.ollama_client import LLMClient, OllamaLLMClient
from dmai_agent.observability.health import HealthChecker
from dmai_agent.observability.logging_setup import configure_logging
from dmai_agent.observability.telemetry_pipeline import (
    TelemetryPipeline,
    derive_source_from_session_key,
)
from dmai_agent.persistence.admin_store import AdminStore
from dmai_agent.persistence.csv_catalog_store import CsvCatalogStore
from dmai_agent.persistence.mongo_store import MongoPersistenceService
from dmai_agent.persistence.telemetry_store import TelemetryStore
from dmai_agent.persistence.schemas import (
    SESSION_KEY_PATTERN,
    Campaign,
    ConversationTurn,
    HistorySearchResult,
    SavedNote,
    compute_next_suggested_step,
)
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.embeddings import BgeM3EmbeddingProvider
from dmai_agent.rag.qdrant_store import QdrantCorpusStore, build_qdrant_client
from dmai_agent.rag.retriever import HybridRetriever
from dmai_agent.rag.sync_service import CorpusSyncService
from dmai_agent.tools.catalog_info_tool import CatalogInfoTool
from dmai_agent.tools.csv_mongo_tool import MongoCsvTool
from dmai_agent.tools.math_tool import MathTool
from dmai_agent.tools.rules_search_tool import RulesSearchTool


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
    csv_store: CsvCatalogStore | None = None
    csv_tool: MongoCsvTool | None = None
    rules_search_tool: Any | None = None
    catalog_info_tool: Any | None = None
    math_tool: Any | None = None
    inference_gate: InferenceGate | None = None
    write_serializer: WriteSerializer | None = None
    telemetry_store: TelemetryStore | None = None
    telemetry_pipeline: TelemetryPipeline | None = None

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
                db_name=self.settings.mongodb_agent_db,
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
                db_name=self.settings.mongodb_agent_db,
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

        if self.csv_store is None:
            self.csv_store = CsvCatalogStore(
                uri=self.settings.mongo_uri,
                db_name=self.settings.mongodb_agent_db,
                client=shared_mongo_client,
                write_serializer=self.write_serializer,
            )
        elif hasattr(self.csv_store, "write_serializer"):
            self.csv_store.write_serializer = self.write_serializer
        if self.csv_tool is None:
            self.csv_tool = MongoCsvTool(store=self.csv_store)
        if getattr(self.workflow, "csv_tool", None) is None:
            self.workflow.csv_tool = self.csv_tool
        if self.rules_search_tool is None:
            self.rules_search_tool = RulesSearchTool(
                retriever=self.retriever,
                timeout_seconds=self.settings.rules_rag_retrieval_timeout_seconds,
                score_threshold=self.settings.effective_rules_rag_score_threshold,
            )
        if self.catalog_info_tool is None and self.corpus_sync is not None:
            self.catalog_info_tool = CatalogInfoTool(registry=self.corpus_sync.registry)
        if self.math_tool is None:
            self.math_tool = MathTool()
        if getattr(self.workflow, "catalog_info_tool", None) is None:
            self.workflow.catalog_info_tool = self.catalog_info_tool
        subgraph = getattr(self.workflow, "rules_rag_subgraph", None)
        if subgraph is not None:
            if getattr(subgraph, "csv_tool", None) is None:
                subgraph.csv_tool = self.csv_tool
            if getattr(subgraph, "rules_search_tool", None) is None:
                subgraph.rules_search_tool = self.rules_search_tool
            if getattr(subgraph, "catalog_info_tool", None) is None:
                subgraph.catalog_info_tool = self.catalog_info_tool
            if getattr(subgraph, "math_tool", None) is None:
                subgraph.math_tool = self.math_tool

        if self.telemetry_store is None:
            self.telemetry_store = TelemetryStore(
                uri=self.settings.mongo_uri,
                db_name=self.settings.mongodb_telemetry_db,
                client=shared_mongo_client,
                retention_days=self.settings.telemetry_retention_days,
                write_serializer=self.write_serializer,
            )
        elif hasattr(self.telemetry_store, "write_serializer"):
            self.telemetry_store.write_serializer = self.write_serializer
        if self.telemetry_pipeline is None:
            self.telemetry_pipeline = TelemetryPipeline(
                store=self.telemetry_store,
                enabled=self.settings.telemetry_enabled,
                max_query_chars=self.settings.telemetry_max_query_chars,
                max_response_chars=self.settings.telemetry_max_response_chars,
                write_timeout_seconds=self.settings.telemetry_write_timeout_seconds,
                hash_salt=self.settings.telemetry_hash_salt,
                jwt_secret=self.settings.jwt_secret,
            )

    async def aclose(self) -> None:
        """Cleanly release async/sync resources."""
        if self.telemetry_pipeline is not None:
            with suppress(Exception):
                await self.telemetry_pipeline.flush(timeout_seconds=5.0)
        aclose_fn = getattr(self.llm_client, "aclose", None)
        if callable(aclose_fn):
            with suppress(Exception):
                await aclose_fn()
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
    """Initialize Qdrant, OllamaLLMClient, MongoPersistenceService, and AgentWorkflow."""
    qdrant_client = build_qdrant_client(
        qdrant_uri=settings.qdrant_uri,
        qdrant_api=settings.qdrant_api,
    )
    store = QdrantCorpusStore(client=qdrant_client, collection_name=settings.qdrant_collection)
    embedding_provider = BgeM3EmbeddingProvider(
        model_name=settings.embedding_model_name,
        device=settings.embedding_device,
        max_length=settings.embedding_max_length,
    )
    threshold = settings.rag_score_threshold
    retriever = HybridRetriever(
        store=store,
        embedding_provider=embedding_provider,
        default_top_k=settings.rag_top_k,
        default_score_threshold=threshold,
    )

    llm_client = OllamaLLMClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.ollama_timeout_seconds,
        temperature=settings.ollama_temperature,
        think=settings.ollama_think,
    )
    write_serializer = WriteSerializer()
    inference_gate = InferenceGate(
        max_concurrency=settings.inference_max_concurrency,
        queue_timeout_seconds=settings.inference_queue_timeout_seconds,
    )

    persistence = MongoPersistenceService(
        uri=settings.mongo_uri,
        db_name=settings.mongodb_agent_db,
        write_serializer=write_serializer,
    )
    csv_store = CsvCatalogStore(
        uri=settings.mongo_uri,
        db_name=settings.mongodb_agent_db,
        client=persistence._client,
        write_serializer=write_serializer,
    )
    csv_tool = MongoCsvTool(store=csv_store)
    rules_search_tool = RulesSearchTool(
        retriever=retriever,
        timeout_seconds=settings.rules_rag_retrieval_timeout_seconds,
        score_threshold=settings.effective_rules_rag_score_threshold,
    )
    math_tool = MathTool()
    registry = DocumentRegistry(
        uri=settings.mongo_uri,
        db_name=settings.mongodb_agent_db,
        client=persistence._client,
        write_serializer=write_serializer,
    )
    catalog_info_tool = CatalogInfoTool(registry=registry)

    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm_client,
        persistence=persistence,
        score_threshold=threshold,
        top_k=settings.rag_top_k,
        session_history_window=settings.session_history_window,
        generation_timeout_seconds=settings.ollama_timeout_seconds,
        llm_generation_timeout_seconds=settings.ollama_timeout_seconds,
        context_max_chars=settings.rag_context_max_chars,
        inference_gate=inference_gate,
        csv_tool=csv_tool,
        catalog_info_tool=catalog_info_tool,
    )
    rules_rag_subgraph = build_rules_rag_subgraph(
        llm_client=llm_client,
        retriever=retriever,
        inference_gate=inference_gate,
        history_turns=settings.rules_rag_history_turns,
        score_threshold=settings.effective_rules_rag_score_threshold,
        per_query_k=settings.rules_rag_per_query_k,
        total_k=settings.rules_rag_total_k,
        max_generation_attempts=settings.rules_rag_max_generation_attempts,
        max_answer_chars=settings.rules_rag_max_answer_chars,
        context_max_chars=settings.rag_context_max_chars,
        rewrite_timeout_seconds=settings.rules_rag_rewrite_timeout_seconds,
        verify_timeout_seconds=settings.rules_rag_verify_timeout_seconds,
        retrieval_timeout_seconds=settings.rules_rag_retrieval_timeout_seconds,
        generation_timeout_seconds=settings.llm_generation_timeout_seconds,
        csv_tool=csv_tool,
        rules_search_tool=rules_search_tool,
        catalog_info_tool=catalog_info_tool,
        math_tool=math_tool,
    )
    workflow.rules_rag_subgraph = rules_rag_subgraph

    admin_store = AdminStore(
        uri=settings.mongo_uri,
        db_name=settings.mongodb_agent_db,
        client=persistence._client,
        write_serializer=write_serializer,
    )
    admin_auth = AdminAuthService(settings=settings)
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
        csv_store=csv_store,
        csv_tool=csv_tool,
        rules_search_tool=rules_search_tool,
        catalog_info_tool=catalog_info_tool,
        math_tool=math_tool,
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
        if runtime.csv_store is not None:
            await runtime.csv_store.ensure_indexes()
        if runtime.telemetry_store is not None:
            try:
                await runtime.telemetry_store.ensure_indexes()
            except Exception as exc:
                logger.warning(
                    f"No se pudieron inicializar índices de telemetría en el arranque: {type(exc).__name__}"
                )
        if runtime.admin_auth is not None and runtime.admin_store is not None:
            await runtime.admin_auth.sync_admin_user(runtime.admin_store)
        embedding_provider = getattr(runtime.retriever, "embedding_provider", None)
        warmup_fn = getattr(embedding_provider, "warmup", None)
        if callable(warmup_fn):
            try:
                await asyncio.to_thread(warmup_fn)
            except Exception as exc:
                logger.warning(
                    f"No se pudo precalentar el modelo de embeddings en el arranque (se cargará bajo demanda): {exc}"
                )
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
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "Authorization",
            "X-Agent-Service-Token",
            "X-Request-ID",
        ],
    )

    def verify_agent_service_token(request: Request) -> None:
        runtime: AgentRuntime = request.app.state.runtime
        expected = str(getattr(runtime.settings, "agent_service_token", "") or "")
        provided = request.headers.get("X-Agent-Service-Token", "")
        if not expected or not provided or not hmac.compare_digest(provided, expected):
            logger.bind(
                event="harness_guardrail",
                failure_type="security",
                layer="input",
                reason="unauthorized_service",
            ).warning("Petición /agent/* rechazada por credencial de servicio inválida o ausente.")
            raise HTTPException(
                status_code=401,
                detail="Credencial de servicio ausente o inválida.",
            )

    application.include_router(admin_auth_router)
    application.include_router(admin_documents_router)
    application.include_router(admin_chat_router)
    application.include_router(admin_telemetry_router)
    application.include_router(telemetry_ingest_router)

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

    @application.post(
        "/agent/query",
        response_model=AgentQueryResponse,
        dependencies=[Depends(verify_agent_service_token)],
    )
    async def post_agent_query(
        payload: AgentQueryRequest,
        request: Request,
    ) -> AgentQueryResponse:
        """Process a player query through the deterministic Tool-First LangGraph workflow."""
        runtime: AgentRuntime = request.app.state.runtime
        started = time.perf_counter()
        source = derive_source_from_session_key(payload.session_key)
        try:
            state = await runtime.workflow.ainvoke(
                session_key=payload.session_key,
                query=payload.query,
            )
        except asyncio.CancelledError:
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            if runtime.telemetry_pipeline is not None:
                runtime.telemetry_pipeline.enqueue(
                    source=source,
                    session_key=payload.session_key,
                    query=payload.query,
                    user_id=payload.user_id,
                    latency_ms=elapsed_ms,
                    decision_override="cancelled",
                    failure_type_override="runtime",
                    guardrail_layer_override="runtime",
                    guardrail_reason_override="cancelled_by_client",
                    error_code="CancelledError",
                )
            raise
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            if runtime.telemetry_pipeline is not None:
                runtime.telemetry_pipeline.enqueue(
                    source=source,
                    session_key=payload.session_key,
                    query=payload.query,
                    user_id=payload.user_id,
                    latency_ms=elapsed_ms,
                    decision_override="runtime_error",
                    failure_type_override="runtime",
                    guardrail_layer_override="runtime",
                    guardrail_reason_override=type(exc).__name__,
                    error_code=type(exc).__name__,
                )
            raise

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        if runtime.telemetry_pipeline is not None:
            runtime.telemetry_pipeline.enqueue(
                source=source,
                session_key=payload.session_key,
                query=payload.query,
                state=state,
                user_id=payload.user_id,
                latency_ms=state.get("latency_ms") if state.get("latency_ms") is not None else elapsed_ms,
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

    @application.post(
        "/agent/context",
        response_model=GuardedContextResponse,
        dependencies=[Depends(verify_agent_service_token)],
    )
    async def post_agent_context(
        payload: GuardedContextRequest,
        request: Request,
    ) -> GuardedContextResponse:
        """Dual-mode FR-001 endpoint returning validated Qdrant/MongoDB prompts or deterministic cutoff for direct Ollama consumers."""
        runtime: AgentRuntime = request.app.state.runtime
        recent_turns = (
            [
                ConversationTurn(role=msg.role, content=msg.content)
                for msg in payload.recent_history[-4:]
            ]
            if payload.recent_history
            else None
        )
        ctx = await runtime.workflow.prepare_context(
            session_key=payload.session_key,
            query=payload.query,
            recent_history=recent_turns,
        )
        return GuardedContextResponse(
            session_key=payload.session_key,
            intent=ctx["intent"],
            decision=ctx["decision"],
            allow_llm=bool(ctx["allow_llm"]),
            cutoff_message=ctx.get("cutoff_message"),
            system_prompt=ctx.get("system_prompt"),
            user_prompt=ctx.get("user_prompt"),
            rewritten_query=ctx.get("rewritten_query"),
            sources=list(ctx.get("sources", [])),
            max_score=ctx.get("max_score"),
            persistence_available=bool(ctx.get("persistence_available", True)),
            character_sheet=ctx.get("character_sheet"),
            next_suggested_step=ctx.get("next_suggested_step"),
        )

    @application.get(
        "/agent/sessions/{session_key}/character",
        response_model=CharacterSheetResponse,
        dependencies=[Depends(verify_agent_service_token)],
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

    @application.post(
        "/agent/sessions/{session_key}/history/search",
        response_model=HistorySearchResult,
        dependencies=[Depends(verify_agent_service_token)],
    )
    async def search_session_history(
        session_key: str,
        payload: HistorySearchRequest,
        request: Request,
    ) -> HistorySearchResult:
        """Isolated on-demand search over a single session's conversation history."""
        cleaned_key = session_key.strip()
        if not SESSION_KEY_PATTERN.match(cleaned_key):
            raise HTTPException(
                status_code=422,
                detail="session_key inválido. Use discord:thread:<id>, discord:dm:<id> o admin:<session_id>.",
            )
        runtime: AgentRuntime = request.app.state.runtime
        return await runtime.persistence.search_session_history(
            session_key=cleaned_key,
            query=payload.query,
            limit=payload.limit,
        )

    @application.post(
        "/agent/campaigns",
        response_model=Campaign,
        dependencies=[Depends(verify_agent_service_token)],
    )
    async def create_campaign(
        payload: CampaignCreateRequest,
        request: Request,
    ) -> Campaign:
        """Create a campaign isolated by owner_user_id and private thread session_key."""
        runtime: AgentRuntime = request.app.state.runtime
        campaign = Campaign(
            owner_user_id=payload.owner_user_id,
            session_key=payload.session_key,
            title=payload.title,
            description=payload.description,
        )
        return await runtime.persistence.create_campaign(campaign)

    @application.get(
        "/agent/campaigns",
        response_model=list[Campaign],
        dependencies=[Depends(verify_agent_service_token)],
    )
    async def list_campaigns(
        owner_user_id: str,
        request: Request,
        session_key: str | None = None,
    ) -> list[Campaign]:
        """List campaigns belonging exclusively to owner_user_id."""
        runtime: AgentRuntime = request.app.state.runtime
        return await runtime.persistence.list_campaigns(
            owner_user_id=owner_user_id,
            session_key=session_key,
        )

    @application.patch(
        "/agent/campaigns/{campaign_id}",
        response_model=Campaign,
        dependencies=[Depends(verify_agent_service_token)],
    )
    async def update_campaign(
        campaign_id: str,
        payload: CampaignUpdateRequest,
        request: Request,
    ) -> Campaign:
        """Update a campaign belonging exclusively to owner_user_id."""
        runtime: AgentRuntime = request.app.state.runtime
        try:
            updated = await runtime.persistence.update_campaign(
                campaign_id,
                owner_user_id=payload.owner_user_id,
                title=payload.title,
                description=payload.description,
                status=payload.status,
            )
        except PermissionError as exc:
            logger.bind(
                event="harness_guardrail",
                failure_type="security",
                layer="input",
                reason="owner_mismatch",
            ).warning("Intento de modificación de campaña ajena rechazado.")
            raise HTTPException(
                status_code=403,
                detail="No tienes permisos para acceder a este recurso.",
            ) from exc
        if updated is None:
            raise HTTPException(status_code=404, detail="Campaña no encontrada.")
        return updated

    @application.post(
        "/agent/notes",
        response_model=SavedNote,
        dependencies=[Depends(verify_agent_service_token)],
    )
    async def create_note(
        payload: SavedNoteCreateRequest,
        request: Request,
    ) -> SavedNote:
        """Create a saved note isolated by owner_user_id and session_key."""
        runtime: AgentRuntime = request.app.state.runtime
        note = SavedNote(
            owner_user_id=payload.owner_user_id,
            session_key=payload.session_key,
            campaign_id=payload.campaign_id,
            title=payload.title,
            content=payload.content,
            tags=payload.tags,
        )
        return await runtime.persistence.create_note(note)

    @application.get(
        "/agent/notes",
        response_model=list[SavedNote],
        dependencies=[Depends(verify_agent_service_token)],
    )
    async def list_notes(
        owner_user_id: str,
        request: Request,
        session_key: str | None = None,
        query: str | None = None,
    ) -> list[SavedNote]:
        """List or search saved notes belonging exclusively to owner_user_id."""
        runtime: AgentRuntime = request.app.state.runtime
        return await runtime.persistence.list_notes(
            owner_user_id=owner_user_id,
            session_key=session_key,
            query=query,
        )

    return application


app = create_app()
