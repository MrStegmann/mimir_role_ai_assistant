"""FastAPI integration tests for single-load lifespan, non-blocking /health (<500 ms), and E2E /agent/* endpoints."""

from __future__ import annotations

import asyncio
from pathlib import Path
import re
import time

import pytest
from httpx import ASGITransport, AsyncClient

from dmai_agent.api.app import AgentRuntime, DeferredLocalLLMClient, create_app
from dmai_agent.config import Settings
from dmai_agent.graph.prefilter import NO_DATA_MESSAGE, OUT_OF_DOMAIN_MESSAGE
from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.llm.loader import LoadedModelHandle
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


@pytest.mark.asyncio
async def test_lifespan_single_load_and_non_blocking_health_during_slow_inference(
    sample_search_results: list[SearchResult],
) -> None:
    """US4 / SC-005: Model loads once in lifespan, and GET /health responds in <500 ms during slow inference."""
    load_count = 0
    slow_llm = DeterministicFakeLLMClient(
        canned_response="La iniciativa se tira con 1d10 + Agilidad.",
        delay_seconds=0.6,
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

    app = create_app(runtime_factory=runtime_factory)

    async with app.router.lifespan_context(app):
        assert load_count == 1
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Launch a slow LLM query in background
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

            # While LLM lock is held, call /health and measure latency
            start_health = time.perf_counter()
            health_resp = await client.get("/health")
            health_ms = (time.perf_counter() - start_health) * 1000.0

            assert health_resp.status_code == 200
            assert health_ms < 500.0
            health_data = health_resp.json()
            assert health_data["status"] == "ok"
            assert health_data["model_loaded"] is True
            assert health_data["qdrant_connected"] is True
            assert health_data["mongodb_connected"] is True

            query_resp = await query_task
            assert query_resp.status_code == 200
            qdata = query_resp.json()
            assert qdata["llm_invoked"] is True
            assert "Fuentes del manual:" not in qdata["response"]

    # After lifespan exit, resources were cleaned up and model was loaded only once
    assert load_count == 1
    assert slow_llm.closed is True
    assert qdrant_client.closed is True


@pytest.mark.asyncio
async def test_e2e_agent_endpoints_cutoffs_character_persistence_and_degraded_health(
    sample_search_results: list[SearchResult],
) -> None:
    """E2E validation of POST /agent/query, GET /agent/sessions/{session_key}/character, and degraded MongoDB."""
    fast_llm = DeterministicFakeLLMClient(
        canned_response="Raza Enano y profesión Herrería registradas según el manual."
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

    app = create_app(runtime_factory=runtime_factory)

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Invalid session_key returns 422
            bad_resp = await client.post(
                "/agent/query",
                json={"session_key": "master:secret", "query": "Hola"},
            )
            assert bad_resp.status_code == 422

            # 2. Out-of-domain cutoff (< 1 s per SC-002)
            start_cutoff = time.perf_counter()
            ood_resp = await client.post(
                "/agent/query",
                json={"session_key": "admin:e2e-1", "query": "Dame una receta de tortilla de patatas"},
            )
            cutoff_ms = (time.perf_counter() - start_cutoff) * 1000.0
            assert ood_resp.status_code == 200
            assert cutoff_ms < 1000.0
            assert ood_resp.json()["decision"] == "out_of_domain_cutoff"
            assert ood_resp.json()["response"] == OUT_OF_DOMAIN_MESSAGE
            assert ood_resp.json()["llm_invoked"] is False

            # 3. Character creation turn + GET /agent/sessions/{session_key}/character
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

            # 4. Non-existent character session returns 404
            not_found_resp = await client.get("/agent/sessions/discord:thread:nonexistent/character")
            assert not_found_resp.status_code == 404

            # 5. Below-threshold query returns exact no_data_cutoff (< 1 s per SC-002)
            retriever.results = []
            start_nodata = time.perf_counter()
            nodata_resp = await client.post(
                "/agent/query",
                json={"session_key": "admin:e2e-1", "query": "¿Qué reglas hay sobre submarinos nucleares?"},
            )
            nodata_ms = (time.perf_counter() - start_nodata) * 1000.0
            assert nodata_resp.status_code == 200
            assert nodata_ms < 1000.0
            assert nodata_resp.json()["decision"] == "no_data_cutoff"
            assert nodata_resp.json()["response"] == NO_DATA_MESSAGE
            assert nodata_resp.json()["llm_invoked"] is False

            # 6. MongoDB outage returns 503 on GET /agent/sessions/{session_key}/character and degrades gracefully on POST /agent/query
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


@pytest.mark.asyncio
async def test_lifespan_non_blocking_background_model_warmup_and_health_transition(
    sample_search_results: list[SearchResult],
) -> None:
    """Ensure lifespan yields immediately while DeferredLocalLLMClient warms up in the background."""
    load_calls = 0
    underlying_fake_llm = DeterministicFakeLLMClient(
        canned_response="La iniciativa se tira con 1d10 + Agilidad.",
    )
    mongo_client = FakeMotorClient()
    persistence = MongoPersistenceService(client=mongo_client)
    retriever = FakeHybridRetriever(results=sample_search_results)
    qdrant_client = FakeQdrantClient()

    def slow_loader(cfg: Settings) -> LoadedModelHandle:
        nonlocal load_calls
        load_calls += 1
        time.sleep(0.25)
        return LoadedModelHandle(
            model_id=cfg.llm_model_id,
            quantization_active="fp32",
            device_active="cpu",
            tokenizer=object(),
            model=object(),
        )

    def runtime_factory(cfg: Settings) -> AgentRuntime:
        deferred_llm = DeferredLocalLLMClient(
            settings=cfg,
            loader_fn=slow_loader,
            client_factory=lambda handle, max_tokens: underlying_fake_llm,
        )
        workflow = AgentWorkflow(
            retriever=retriever,
            llm_client=deferred_llm,
            persistence=persistence,
            score_threshold=0.015,
        )
        return AgentRuntime(
            settings=cfg,
            qdrant_client=qdrant_client,
            retriever=retriever,
            llm_client=deferred_llm,
            persistence=persistence,
            workflow=workflow,
            model_id=deferred_llm.model_id,
            quantization_active=deferred_llm.quantization_active,
            model_loaded=deferred_llm.is_loaded,
        )

    app = create_app(runtime_factory=runtime_factory)

    start_lifespan = time.perf_counter()
    async with app.router.lifespan_context(app):
        lifespan_enter_ms = (time.perf_counter() - start_lifespan) * 1000.0
        # Lifespan must not block on the 250 ms synchronous model download/load
        assert lifespan_enter_ms < 150.0

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Immediate /health/live responds 200 while /health responds 503 during warmup
            live_health = await client.get("/health/live")
            assert live_health.status_code == 200
            assert live_health.json() == {"status": "alive"}

            early_health = await client.get("/health")
            assert early_health.status_code == 503
            early_data = early_health.json()
            assert early_data["model_loaded"] is False
            assert early_data["status"] == "unavailable"
            assert early_data["components"]["model"]["status"] == "unhealthy"
            assert early_data["components"]["model"]["reason"] == "not_loaded"

            # Wait for background warmup to complete (or trigger query which awaits single-load lock)
            query_resp = await client.post(
                "/agent/query",
                json={
                    "session_key": "discord:thread:warmup-1",
                    "query": "¿Cómo funciona la iniciativa en combate?",
                },
            )
            assert query_resp.status_code == 200
            assert query_resp.json()["llm_invoked"] is True

            ready_health = await client.get("/health")
            assert ready_health.status_code == 200
            ready_data = ready_health.json()
            assert ready_data["model_loaded"] is True
            assert ready_data["status"] == "ok"
            assert ready_data["quantization_active"] == "fp32"

    assert load_calls == 1
    assert underlying_fake_llm.closed is True


def test_docker_compose_api_agent_has_hf_cache_volume_and_healthcheck_start_period() -> None:
    """Regression test: api-agent in docker-compose.yml mounts HF cache volume and sets healthcheck start_period."""
    repo_root = Path(__file__).resolve().parents[3]
    compose_text = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")

    assert "/root/.cache/huggingface" in compose_text
    assert "HF_HOME=/root/.cache/huggingface" in compose_text
    assert "start_period:" in compose_text


