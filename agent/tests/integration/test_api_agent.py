"""FastAPI integration tests for Ollama lifespan, non-blocking /health (<500 ms), and dual-mode /agent/* endpoints."""

from __future__ import annotations

import asyncio
from pathlib import Path
import re
import time

import pytest
from httpx import ASGITransport, AsyncClient

from dmai_agent.api.app import AgentRuntime, create_app
from dmai_agent.config import Settings
from dmai_agent.graph.prefilter import NO_DATA_MESSAGE, OUT_OF_DOMAIN_MESSAGE
from dmai_agent.graph.prompts import build_mixed_greeting_out_of_domain_response
from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.rag.schemas import SearchResult
from tests.conftest import DeterministicFakeLLMClient, FakeHybridRetriever
from tests.unit.test_mongo_store import FakeMotorClient, MongoPersistenceService


class FakeQdrantClient:
    def __init__(self) -> None:
        self.closed = False

    def get_collections(self) -> list[str]:
        return ["dmai_manual"]

    def close(self) -> None:
        self.closed = True


def _make_settings() -> Settings:
    return Settings(
        qdrant_uri="http://localhost:6333",
        qdrant_collection="dmai_manual",
        mongo_uri="mongodb://localhost:27017",
        mongodb_agent_db="dmai_test",
        ollama_base_url="http://localhost:11434",
        ollama_model="test-ollama-model",
        ollama_timeout_seconds=30.0,
        ollama_temperature=0.0,
        agent_service_token="t" * 40,
    )


@pytest.mark.asyncio
async def test_lifespan_single_load_and_non_blocking_health_during_slow_inference(
    sample_search_results: list[SearchResult],
) -> None:
    """US4 / SC-006: Runtime initializes once in lifespan, and GET /health responds in <500 ms during slow Ollama inference."""
    load_count = 0
    slow_llm = DeterministicFakeLLMClient(
        canned_response="La iniciativa se tira con 1d10 + Agilidad.",
        delay_seconds=0.6,
        model_id="test-ollama-model",
        quantization_active="ollama",
    )
    mongo_client = FakeMotorClient()
    persistence = MongoPersistenceService(client=mongo_client)
    retriever = FakeHybridRetriever(results=sample_search_results)
    qdrant_client = FakeQdrantClient()

    def runtime_factory(cfg: Settings) -> AgentRuntime:
        nonlocal load_count
        load_count += 1
        workflow = AgentWorkflow(
            retriever=retriever,
            llm_client=slow_llm,
            persistence=persistence,
            score_threshold=0.015,
        )
        return AgentRuntime(
            settings=cfg,
            qdrant_client=qdrant_client,
            retriever=retriever,
            llm_client=slow_llm,
            persistence=persistence,
            workflow=workflow,
            model_id=slow_llm.model_id,
            quantization_active=slow_llm.quantization_active,
            model_loaded=True,
        )

    app = create_app(settings=_make_settings(), runtime_factory=runtime_factory)

    async with app.router.lifespan_context(app):
        assert load_count == 1
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"X-Agent-Service-Token": "t" * 40},
        ) as client:
            query_task = asyncio.create_task(
                client.post(
                    "/agent/query",
                    json={
                        "session_key": "discord:thread:perf-1",
                        "query": "¿Cómo funciona la iniciativa en combate?",
                    },
                )
            )
            await asyncio.sleep(0.05)

            start_health = time.perf_counter()
            health_resp = await client.get("/health")
            health_ms = (time.perf_counter() - start_health) * 1000.0

            assert health_resp.status_code == 200
            assert health_ms < 500.0
            health_data = health_resp.json()
            assert health_data["status"] == "ok"
            assert health_data["model_loaded"] is True
            assert health_data["model_id"] == "test-ollama-model"
            assert health_data["quantization_active"] == "ollama"
            assert health_data["qdrant_connected"] is True
            assert health_data["mongodb_connected"] is True

            # Deterministic out-of-domain cutoff also responds in <500 ms concurrently
            start_ood = time.perf_counter()
            ood_resp = await client.post(
                "/agent/query",
                json={"session_key": "admin:concurrent-ood", "query": "Dame una receta de paella"},
            )
            ood_ms = (time.perf_counter() - start_ood) * 1000.0
            assert ood_resp.status_code == 200
            assert ood_ms < 500.0
            assert ood_resp.json()["decision"] == "out_of_domain_cutoff"

            query_resp = await query_task
            assert query_resp.status_code == 200
            qdata = query_resp.json()
            assert qdata["llm_invoked"] is True
            assert qdata["sources"]
            assert "Fuentes del manual:" not in qdata["response"]

    assert load_count == 1
    assert slow_llm.closed is True
    assert qdrant_client.closed is True


@pytest.mark.asyncio
async def test_e2e_dual_mode_query_and_context_endpoints_and_degraded_persistence(
    sample_search_results: list[SearchResult],
) -> None:
    """E2E validation of POST /agent/query, POST /agent/context, GET /agent/sessions/{session_key}/character, and MongoDB outage."""
    fast_llm = DeterministicFakeLLMClient(
        canned_response="Raza Enano y profesión Herrería registradas según el manual.",
        model_id="test-ollama-model",
        quantization_active="ollama",
    )
    mongo_client = FakeMotorClient()
    persistence = MongoPersistenceService(client=mongo_client)
    retriever = FakeHybridRetriever(results=sample_search_results)
    qdrant_client = FakeQdrantClient()

    def runtime_factory(cfg: Settings) -> AgentRuntime:
        workflow = AgentWorkflow(
            retriever=retriever,
            llm_client=fast_llm,
            persistence=persistence,
            score_threshold=0.015,
        )
        return AgentRuntime(
            settings=cfg,
            qdrant_client=qdrant_client,
            retriever=retriever,
            llm_client=fast_llm,
            persistence=persistence,
            workflow=workflow,
            model_id=fast_llm.model_id,
            quantization_active=fast_llm.quantization_active,
            model_loaded=True,
        )

    app = create_app(settings=_make_settings(), runtime_factory=runtime_factory)

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"X-Agent-Service-Token": "t" * 40},
        ) as client:
            # 1. Invalid session_key returns 422
            bad_resp = await client.post(
                "/agent/query",
                json={"session_key": "master:secret", "query": "Hola"},
            )
            assert bad_resp.status_code == 422

            # 2. Pure greeting invokes Ollama naturally
            greet_resp = await client.post(
                "/agent/query",
                json={"session_key": "admin:e2e-1", "query": "¡Hola! ¿Cómo estás?"},
            )
            assert greet_resp.status_code == 200
            assert greet_resp.json()["intent"] == "greeting"
            assert greet_resp.json()["decision"] == "greeting_llm"
            assert greet_resp.json()["llm_invoked"] is True

            # 3. Out-of-domain & mixed greeting cutoffs (< 1 s)
            ood_resp = await client.post(
                "/agent/query",
                json={"session_key": "admin:e2e-1", "query": "Dame una receta de tortilla de patatas"},
            )
            assert ood_resp.status_code == 200
            assert ood_resp.json()["decision"] == "out_of_domain_cutoff"
            assert ood_resp.json()["response"] == OUT_OF_DOMAIN_MESSAGE
            assert ood_resp.json()["llm_invoked"] is False

            mixed_resp = await client.post(
                "/agent/query",
                json={"session_key": "admin:e2e-1", "query": "Hola, ¿me das una receta de paella?"},
            )
            assert mixed_resp.status_code == 200
            assert mixed_resp.json()["decision"] == "out_of_domain_cutoff"
            assert mixed_resp.json()["response"] == build_mixed_greeting_out_of_domain_response()
            assert mixed_resp.json()["llm_invoked"] is False

            # 4. Dual-mode POST /agent/context for valid rules query
            ctx_resp = await client.post(
                "/agent/context",
                json={"session_key": "discord:thread:ctx-1", "query": "¿Cómo funciona la iniciativa?"},
            )
            assert ctx_resp.status_code == 200
            ctx_data = ctx_resp.json()
            assert ctx_data["allow_llm"] is True
            assert ctx_data["decision"] == "ready_for_ollama"
            assert "[CONTEXTO DEL MANUAL]" in ctx_data["user_prompt"]
            assert ctx_data["sources"]

            # 5. Character creation turn + GET /agent/sessions/{session_key}/character
            char_resp = await client.post(
                "/agent/query",
                json={
                    "session_key": "discord:thread:char-99",
                    "query": "Quiero crear mi personaje con raza: Enano y profesion: Herrería",
                },
            )
            assert char_resp.status_code == 200
            cdata = char_resp.json()
            assert cdata["intent"] == "character_creation"
            assert cdata["character_sheet"]["raza_linaje"] == "Enano"
            assert cdata["character_sheet"]["profesion"] == "Herrería"

            get_sheet_resp = await client.get("/agent/sessions/discord:thread:char-99/character")
            assert get_sheet_resp.status_code == 200
            sdata = get_sheet_resp.json()
            assert sdata["character_sheet"]["raza_linaje"] == "Enano"
            assert "atributos" in sdata["next_suggested_step"]

            # 6. Non-existent character session returns 404
            not_found_resp = await client.get("/agent/sessions/discord:thread:nonexistent/character")
            assert not_found_resp.status_code == 404

            # 7. Below-threshold query returns exact no_data_cutoff on both /agent/query and /agent/context
            retriever.results = []
            nodata_resp = await client.post(
                "/agent/query",
                json={"session_key": "admin:e2e-1", "query": "¿Qué reglas hay sobre submarinos nucleares?"},
            )
            assert nodata_resp.status_code == 200
            assert nodata_resp.json()["decision"] == "no_data_cutoff"
            assert nodata_resp.json()["response"] == NO_DATA_MESSAGE
            assert nodata_resp.json()["llm_invoked"] is False

            ctx_nodata = await client.post(
                "/agent/context",
                json={"session_key": "admin:e2e-1", "query": "¿Qué reglas hay sobre submarinos nucleares?"},
            )
            assert ctx_nodata.status_code == 200
            assert ctx_nodata.json()["allow_llm"] is False
            assert ctx_nodata.json()["decision"] == "no_data_cutoff"
            assert ctx_nodata.json()["cutoff_message"] == NO_DATA_MESSAGE

            # 8. MongoDB outage degrades gracefully on POST /agent/query and reports 503 on GET /health
            from pymongo.errors import PyMongoError

            retriever.results = sample_search_results
            mongo_client.set_failure(PyMongoError("Simulated MongoDB outage"))
            outage_sheet_resp = await client.get("/agent/sessions/discord:thread:char-99/character")
            assert outage_sheet_resp.status_code == 503

            degraded_health_resp = await client.get("/health")
            assert degraded_health_resp.status_code == 503
            assert degraded_health_resp.json()["status"] == "unavailable"
            assert degraded_health_resp.json()["mongodb_connected"] is False

            degraded_query_resp = await client.post(
                "/agent/query",
                json={"session_key": "admin:e2e-1", "query": "¿Cómo funciona la iniciativa en combate?"},
            )
            assert degraded_query_resp.status_code == 200
            assert degraded_query_resp.json()["persistence_available"] is False
            assert "[Aviso:" in degraded_query_resp.json()["response"]


def test_quickstart_powershell_blocks_do_not_use_posix_curl_alias() -> None:
    """Ensure ```powershell fenced blocks in specs/**/quickstart.md use PowerShell cmdlets instead of POSIX curl."""
    repo_root = Path(__file__).resolve().parents[3]
    quickstart_files = sorted((repo_root / "specs").glob("*/quickstart.md"))
    assert quickstart_files, "Expected at least one specs/*/quickstart.md file"

    powershell_block_re = re.compile(r"```powershell\r?\n(.*?)```", re.DOTALL)
    forbidden_curl_re = re.compile(r"(?m)^\s*curl(?:\s|$)")

    for qs_path in quickstart_files:
        content = qs_path.read_text(encoding="utf-8")
        for match in powershell_block_re.finditer(content):
            block = match.group(1)
            assert not forbidden_curl_re.search(block), (
                f"{qs_path.relative_to(repo_root)} contains bare 'curl' inside a ```powershell block, "
                "which triggers Invoke-WebRequest alias failures in Windows PowerShell 5.1."
            )


def test_docker_compose_api_agent_has_hf_cache_volume_and_healthcheck_start_period() -> None:
    """Regression test: api-agent in docker-compose.yml mounts HF cache volume, passes Ollama vars, and sets healthcheck start_period."""
    repo_root = Path(__file__).resolve().parents[3]
    compose_text = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")

    assert "/root/.cache/huggingface" in compose_text
    assert "HF_HOME=/root/.cache/huggingface" in compose_text
    assert "OLLAMA_BASE_URL=${OLLAMA_BASE_URL}" in compose_text
    assert "OLLAMA_MODEL=${OLLAMA_MODEL}" in compose_text
    assert "start_period:" in compose_text


@pytest.mark.asyncio
async def test_e2e_dm_karma_then_cordura_stateless_rag_isolation() -> None:
    """AC-4.1: In a single DM session, asking about Karma then Cordura yields a pure Cordura answer with zero Karma leakage."""
    from dmai_agent.graph.prompts import QUERY_REWRITER_SYSTEM_PROMPT
    from dmai_agent.rag.schemas import ChunkPayload

    karma_chunk = SearchResult(
        chunk_id="chunk-karma-e2e",
        text="El Karma representa la afinidad espiritual del héroe y permite invocar bendiciones.",
        score=0.06,
        payload=ChunkPayload(
            doc_id="sistema_de_karma",
            tipo="regla",
            categoria="reglas_sistema",
            nivel_rango="general",
            fuente="sistema_de_karma.md :: 1. Qué es el Karma",
        ),
    )
    cordura_chunk = SearchResult(
        chunk_id="chunk-cordura-e2e",
        text="La Cordura mide la resistencia psicológica frente al horror cósmico y se recupera con descanso prolongado.",
        score=0.065,
        payload=ChunkPayload(
            doc_id="sistema_de_cordura",
            tipo="regla",
            categoria="reglas_sistema",
            nivel_rango="general",
            fuente="sistema_de_cordura.md :: 1. Qué es la Cordura",
        ),
    )

    class DualTopicRetriever(FakeHybridRetriever):
        def search(self, query: str, filters=None, limit: int = 5, score_threshold=None):  # type: ignore[override]
            self.calls.append({"query": query, "filters": filters, "limit": limit, "score_threshold": score_threshold})
            if "cordura" in query.lower():
                return [cordura_chunk]
            return [karma_chunk]

    class DualTopicLLM(DeterministicFakeLLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> str:
            self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
            if system_prompt == QUERY_REWRITER_SYSTEM_PROMPT:
                actual = user_prompt.lower().split("[consulta actual]")[-1]
                if "cordura" in actual:
                    return "¿Cómo funciona la Cordura?"
                return "¿Qué es el Karma?"
            if "cordura" in user_prompt.lower():
                return "La Cordura mide la resistencia psicológica frente al horror cósmico."
            return "El Karma representa la afinidad espiritual del héroe."

    llm = DualTopicLLM(model_id="test-ollama-model", quantization_active="ollama")
    mongo_client = FakeMotorClient()
    persistence = MongoPersistenceService(client=mongo_client)
    retriever = DualTopicRetriever(results=[])
    qdrant_client = FakeQdrantClient()

    def runtime_factory(cfg: Settings) -> AgentRuntime:
        workflow = AgentWorkflow(
            retriever=retriever,
            llm_client=llm,
            persistence=persistence,
            score_threshold=0.015,
        )
        return AgentRuntime(
            settings=cfg,
            qdrant_client=qdrant_client,
            retriever=retriever,
            llm_client=llm,
            persistence=persistence,
            workflow=workflow,
            model_id=llm.model_id,
            quantization_active=llm.quantization_active,
            model_loaded=True,
        )

    app = create_app(settings=_make_settings(), runtime_factory=runtime_factory)

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"X-Agent-Service-Token": "t" * 40},
        ) as client:
            dm_session = "discord:dm:user42:chan99"

            # Turn 1: Karma
            resp_karma = await client.post(
                "/agent/query",
                json={"session_key": dm_session, "query": "¿Qué es el Karma?"},
            )
            assert resp_karma.status_code == 200
            karma_data = resp_karma.json()
            assert "karma" in karma_data["response"].lower()
            assert karma_data["sources"] == ["sistema_de_karma.md :: 1. Qué es el Karma"]

            # Turn 2: Cordura immediately after Karma in the same DM
            resp_cordura = await client.post(
                "/agent/query",
                json={"session_key": dm_session, "query": "¿Y cómo funciona la Cordura?"},
            )
            assert resp_cordura.status_code == 200
            cordura_data = resp_cordura.json()
            assert "cordura" in cordura_data["response"].lower()
            assert "karma" not in cordura_data["response"].lower()
            assert cordura_data["sources"] == ["sistema_de_cordura.md :: 1. Qué es la Cordura"]

            # Verify final generation prompt sent to Ollama was strictly stateless
            final_llm_prompt = llm.calls[-1]["user_prompt"]
            assert "[HISTORIAL RECIENTE DE LA SESIÓN]" not in final_llm_prompt
            assert "karma" not in final_llm_prompt.lower()
            assert "cordura" in final_llm_prompt.lower()

            # Verify /agent/context also accepts clean recent_history and returns stateless user_prompt
            ctx_resp = await client.post(
                "/agent/context",
                json={
                    "session_key": "discord:dm:user99:chan88",
                    "query": "¿Cómo funciona la Cordura?",
                    "recent_history": [
                        {"role": "user", "content": "¿Qué es el Karma?"},
                        {"role": "assistant", "content": "El Karma es afinidad espiritual."},
                    ],
                },
            )
            assert ctx_resp.status_code == 200
            ctx_data = ctx_resp.json()
            assert ctx_data["allow_llm"] is True
            assert ctx_data["rewritten_query"] == "¿Cómo funciona la Cordura?"
            assert "[HISTORIAL RECIENTE DE LA SESIÓN]" not in ctx_data["user_prompt"]
            assert "karma" not in ctx_data["user_prompt"].lower()
            assert "cordura" in ctx_data["user_prompt"].lower()


@pytest.mark.asyncio
async def test_lifespan_warms_up_embedding_provider_and_retrieval_does_not_block_event_loop(
    sample_search_results: list[SearchResult],
) -> None:
    """Lifespan calls embedding_provider.warmup() and /agent/context offloads blocking retriever.search() to a worker thread."""
    warmup_calls = 0

    class _WarmupEmbeddingProvider:
        def warmup(self) -> None:
            nonlocal warmup_calls
            warmup_calls += 1

    class _SlowBlockingRetriever:
        def __init__(self, results: list[SearchResult]) -> None:
            self._results = results
            self.embedding_provider = _WarmupEmbeddingProvider()

        def search(
            self,
            query: str,
            filters=None,
            limit: int | None = None,
            score_threshold: float | None = None,
        ) -> list[SearchResult]:
            time.sleep(0.35)
            return list(self._results)

    llm = DeterministicFakeLLMClient(
        canned_response="Respuesta",
        model_id="test-ollama-model",
        quantization_active="ollama",
    )
    mongo_client = FakeMotorClient()
    persistence = MongoPersistenceService(client=mongo_client)
    retriever = _SlowBlockingRetriever(results=sample_search_results)
    qdrant_client = FakeQdrantClient()

    def runtime_factory(cfg: Settings) -> AgentRuntime:
        workflow = AgentWorkflow(
            retriever=retriever,
            llm_client=llm,
            persistence=persistence,
            score_threshold=0.015,
        )
        return AgentRuntime(
            settings=cfg,
            qdrant_client=qdrant_client,
            retriever=retriever,
            llm_client=llm,
            persistence=persistence,
            workflow=workflow,
            model_id=llm.model_id,
            quantization_active=llm.quantization_active,
            model_loaded=True,
        )

    app = create_app(settings=_make_settings(), runtime_factory=runtime_factory)

    async with app.router.lifespan_context(app):
        assert warmup_calls == 1
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"X-Agent-Service-Token": "t" * 40},
        ) as client:
            ctx_task = asyncio.create_task(
                client.post(
                    "/agent/context",
                    json={
                        "session_key": "discord:dm:9001",
                        "query": "¿Cómo funciona la iniciativa?",
                    },
                )
            )
            await asyncio.sleep(0.05)
            live_start = time.perf_counter()
            live_resp = await client.get("/health/live")
            live_elapsed_ms = (time.perf_counter() - live_start) * 1000.0
            ctx_resp = await ctx_task

            assert live_resp.status_code == 200
            assert live_elapsed_ms < 200.0, f"/health/live blocked by retrieval ({live_elapsed_ms:.1f}ms)"
            assert ctx_resp.status_code == 200
            assert ctx_resp.json()["allow_llm"] is True
