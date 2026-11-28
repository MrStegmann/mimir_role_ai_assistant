"""Integration tests for /admin/* Backoffice endpoints (auth, documents CRUD, and test chat)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from qdrant_client import QdrantClient

from dmai_agent.api.admin_auth import ADMIN_COOKIE_NAME, AdminAuthService
from dmai_agent.api.app import AgentRuntime, create_app
from dmai_agent.config import Settings
from dmai_agent.graph.prefilter import NO_DATA_MESSAGE
from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.persistence.admin_store import AdminStore
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.qdrant_store import QdrantCorpusStore
from dmai_agent.rag.schemas import SearchResult
from dmai_agent.rag.sync_service import CorpusSyncService
from tests.conftest import (
    DeterministicFakeEmbeddingProvider,
    DeterministicFakeLLMClient,
    FakeAsyncMongoClient,
    FakeHybridRetriever,
)
from dmai_agent.persistence.mongo_store import MongoPersistenceService


def _build_test_settings(tmp_path: Path, password_hash: str) -> Settings:
    return Settings(
        qdrant_uri="http://localhost:6333",
        qdrant_collection="dmai_admin_test",
        manual_dir=tmp_path / "manual",
        embedding_model_name="BAAI/bge-m3",
        embedding_device="cpu",
        chunk_max_chars=1800,
        rag_top_k=5,
        rag_score_threshold=0.015,
        qdrant_upsert_batch_size=64,
        llm_model_id="Qwen/Qwen2.5-0.5B-Instruct",
        llm_quantization="auto",
        llm_device="cpu",
        llm_max_new_tokens=512,
        mongo_uri="mongodb://localhost:27017",
        mongodb_db="dmai_characters",
        session_history_window=10,
        admin_username="admin",
        admin_password_hash=password_hash,
        jwt_secret="integration-test-secret-key-at-least-32-chars",
        jwt_expire_minutes=60,
        cookie_secure=False,
    )


def _create_test_app(
    tmp_path: Path,
    sample_search_results: list[SearchResult],
):
    bootstrap = AdminAuthService(_build_test_settings(tmp_path, ""))
    pw_hash = bootstrap.hash_password("AdminPass123!")
    cfg = _build_test_settings(tmp_path, pw_hash)

    qdrant_client = QdrantClient(":memory:")
    qdrant_store = QdrantCorpusStore(client=qdrant_client, collection_name=cfg.qdrant_collection)
    embedding_provider = DeterministicFakeEmbeddingProvider()
    mongo_client = FakeAsyncMongoClient()
    admin_store = AdminStore(client=mongo_client, db_name=cfg.mongodb_db)
    registry = DocumentRegistry(client=mongo_client, db_name=cfg.mongodb_db)
    corpus_sync = CorpusSyncService(
        store=qdrant_store,
        registry=registry,
        embedding_provider=embedding_provider,
    )

    retriever = FakeHybridRetriever(results=sample_search_results)
    llm = DeterministicFakeLLMClient(canned_response="Respuesta basada en el manual.")
    persistence = MongoPersistenceService(client=mongo_client, db_name=cfg.mongodb_db)
    workflow = AgentWorkflow(
        retriever=retriever,
        llm_client=llm,
        persistence=persistence,
        score_threshold=0.015,
    )

    def runtime_factory(_cfg: Settings) -> AgentRuntime:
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
            admin_store=admin_store,
            admin_auth=AdminAuthService(cfg),
            corpus_sync=corpus_sync,
        )

    return create_app(settings=cfg, runtime_factory=runtime_factory), qdrant_client, retriever


@pytest.mark.asyncio
async def test_admin_auth_documents_and_chat_e2e(
    tmp_path: Path,
    sample_search_results: list[SearchResult],
) -> None:
    """Full E2E test for /admin/auth/*, /admin/documents/*, and /admin/sessions/*."""
    app, qdrant_client, retriever = _create_test_app(tmp_path, sample_search_results)

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Unauthenticated requests must return 401
            assert (await client.get("/admin/auth/me")).status_code == 401
            assert (await client.get("/admin/documents")).status_code == 401
            assert (await client.get("/admin/sessions")).status_code == 401

            # 2. Invalid login returns 401
            bad_login = await client.post(
                "/admin/auth/login",
                json={"username": "admin", "password": "wrong"},
            )
            assert bad_login.status_code == 401

            # 3. Valid login sets HttpOnly cookie
            ok_login = await client.post(
                "/admin/auth/login",
                json={"username": "admin", "password": "AdminPass123!"},
            )
            assert ok_login.status_code == 200
            assert ok_login.json()["authenticated"] is True
            assert ADMIN_COOKIE_NAME in ok_login.cookies
            set_cookie_header = ok_login.headers.get("set-cookie", "").lower()
            assert "httponly" in set_cookie_header

            me_resp = await client.get("/admin/auth/me")
            assert me_resp.status_code == 200
            assert me_resp.json()["username"] == "admin"

            # 4. Upload validation: reject .pdf (400) and >5 MB (413)
            pdf_resp = await client.post(
                "/admin/documents/upload",
                files={"file": ("manual.pdf", b"%PDF-1.4", "application/pdf")},
            )
            assert pdf_resp.status_code == 400

            big_resp = await client.post(
                "/admin/documents/upload",
                files={"file": ("grande.md", b"a" * (5 * 1024 * 1024 + 1), "text/markdown")},
            )
            assert big_resp.status_code == 413

            # 5. Valid upload (.md) -> 201 and duplicate -> 409
            upload_resp = await client.post(
                "/admin/documents/upload",
                files={
                    "file": (
                        "combate_prueba.md",
                        "# Iniciativa\n\nSe lanza 1d10 más Agilidad.\n\n# Flanqueo\n\nOtorga +2.".encode("utf-8"),
                        "text/markdown",
                    )
                },
            )
            assert upload_resp.status_code == 201
            doc_data = upload_resp.json()
            assert doc_data["doc_id"] == "combate_prueba"
            assert doc_data["status"] == "indexed"
            assert doc_data["chunk_count"] == 2
            assert qdrant_client.count(collection_name="dmai_admin_test", exact=True).count == 2

            dup_resp = await client.post(
                "/admin/documents/upload",
                files={"file": ("combate_prueba.md", b"# Duplicado", "text/markdown")},
            )
            assert dup_resp.status_code == 409

            # 6. Get detail, edit (PUT) and verify zero duplicate Qdrant vectors
            detail_resp = await client.get("/admin/documents/combate_prueba")
            assert detail_resp.status_code == 200
            assert "Iniciativa" in detail_resp.json()["content"]

            put_resp = await client.put(
                "/admin/documents/combate_prueba",
                json={"content": "# Solo una sección\n\nContenido actualizado."},
            )
            assert put_resp.status_code == 200
            assert put_resp.json()["chunk_count"] == 1
            assert qdrant_client.count(collection_name="dmai_admin_test", exact=True).count == 1

            # 7. Delete document -> 204, 0 Qdrant points, physical file gone
            del_resp = await client.delete("/admin/documents/combate_prueba")
            assert del_resp.status_code == 204
            assert qdrant_client.count(collection_name="dmai_admin_test", exact=True).count == 0
            assert not (tmp_path / "manual" / "combate_prueba.md").exists()

            # 8. Admin chat sessions & zero-invention RAG workflow
            create_sess = await client.post("/admin/sessions", json={})
            assert create_sess.status_code == 201
            session_id = create_sess.json()["session_id"]

            chat_ok = await client.post(
                f"/admin/sessions/{session_id}/chat",
                json={"query": "¿Cómo funciona la iniciativa en combate?"},
            )
            assert chat_ok.status_code == 200
            chat_data = chat_ok.json()
            debug_ok = chat_data["assistant_message"]["debug"]
            assert debug_ok["llm_invoked"] is True
            assert len(debug_ok["retrieved_chunks"]) > 0
            assert isinstance(debug_ok["latency_ms"], float)
            assert isinstance(debug_ok["queue_wait_ms"], float)
            assert isinstance(debug_ok["generation_ms"], float)
            assert debug_ok["retrieval_scores"] == [0.032, 0.028]
            assert debug_ok["guardrail_triggered"] is False
            assert debug_ok["generation_timeout_budget_ms"] == 90_000.0
            assert debug_ok["queue_timeout_budget_ms"] == 60_000.0
            assert debug_ok["timeout_risk"] == "ok"

            # Low-score / no-data cutoff check
            retriever.results = []
            chat_nodata = await client.post(
                f"/admin/sessions/{session_id}/chat",
                json={"query": "¿Cuál es el daño de un sable láser en combate?"},
            )
            assert chat_nodata.status_code == 200
            nodata_msg = chat_nodata.json()["assistant_message"]
            assert nodata_msg["content"] == NO_DATA_MESSAGE
            assert nodata_msg["debug"]["decision"] == "no_data_cutoff"
            assert nodata_msg["debug"]["llm_invoked"] is False
            assert nodata_msg["debug"]["guardrail_triggered"] is True
            assert nodata_msg["debug"]["retrieval_scores"] == []

            # Rename & delete session
            bad_rename = await client.patch(
                f"/admin/sessions/{session_id}",
                json={"title": "   "},
            )
            assert bad_rename.status_code == 422

            ok_rename = await client.patch(
                f"/admin/sessions/{session_id}",
                json={"title": "Validación combate"},
            )
            assert ok_rename.status_code == 200
            assert ok_rename.json()["title"] == "Validación combate"

            del_sess = await client.delete(f"/admin/sessions/{session_id}")
            assert del_sess.status_code == 204
            assert (await client.get(f"/admin/sessions/{session_id}/messages")).status_code == 404

            # 9. Logout clears cookie
            logout_resp = await client.post("/admin/auth/logout")
            assert logout_resp.status_code == 200
            assert logout_resp.json()["authenticated"] is False
