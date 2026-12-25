"""Unit tests for dmai_agent.rag.ingest CLI behavior, MongoDB DocumentRegistry wiring, and manual_dir fallback."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from qdrant_client import QdrantClient

from dmai_agent.config import Settings
from dmai_agent.rag import ingest
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.schemas import DocumentRecord
from tests.conftest import FakeAsyncMongoClient


def test_resolve_default_manual_dir_prefers_existing_cwd_or_parent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_root = tmp_path / "repo"
    manual = repo_root / "docs" / "manual"
    agent_dir = repo_root / "agent"
    manual.mkdir(parents=True)
    agent_dir.mkdir(parents=True)

    # When CWD is repo_root, docs/manual exists directly
    monkeypatch.chdir(repo_root)
    assert ingest._resolve_default_manual_dir(Path("docs/manual")) == Path("docs/manual")

    # When CWD is agent/, ../docs/manual is resolved
    monkeypatch.chdir(agent_dir)
    assert ingest._resolve_default_manual_dir(Path("docs/manual")) == Path("../docs/manual")


async def test_async_main_bare_invocation_falls_back_to_settings_manual_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manual = tmp_path / "docs" / "manual"
    manual.mkdir(parents=True)

    fake_settings = Settings(
        qdrant_uri=":memory:",
        qdrant_api="fake-api-key",
        mongo_uri="mongodb://localhost:27017",
        mongodb_agent_db="dmai_test",
        ollama_base_url="http://localhost:11434",
        ollama_model="test-ollama-model",
        manual_dir=manual,
    )
    monkeypatch.setattr(ingest, "get_settings", lambda: fake_settings)
    monkeypatch.setattr(ingest, "_build_qdrant_client", lambda uri, api=None: object())
    monkeypatch.setattr(ingest, "BgeM3EmbeddingProvider", lambda **kwargs: object())

    mock_ingest = AsyncMock(
        return_value=[
            DocumentRecord(
                doc_id="test_doc",
                filename="test_doc.md",
                file_type="md",
                chunk_count=3,
                status="indexed",
            )
        ]
    )
    monkeypatch.setattr(ingest, "ingest_manual_directory", mock_ingest)

    args = ingest.build_arg_parser().parse_args([])
    exit_code = await ingest._async_main(args)

    assert exit_code == 0
    mock_ingest.assert_awaited_once()
    called_dir = mock_ingest.call_args.args[0]
    assert called_dir == manual


async def test_async_main_bare_invocation_returns_error_when_default_dir_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing_dir = tmp_path / "nonexistent" / "manual"
    fake_settings = Settings(
        qdrant_uri=":memory:",
        qdrant_api="fake-api-key",
        mongo_uri="mongodb://localhost:27017",
        mongodb_agent_db="dmai_test",
        ollama_base_url="http://localhost:11434",
        ollama_model="test-ollama-model",
        manual_dir=missing_dir,
    )
    monkeypatch.setattr(ingest, "get_settings", lambda: fake_settings)

    args = ingest.build_arg_parser().parse_args([])
    exit_code = await ingest._async_main(args)

    assert exit_code == 1


async def test_ingest_manual_directory_uses_mongodb_registry_and_indexes_md_txt_csv(
    tmp_path: Path,
    qdrant_memory_client: QdrantClient,
    fake_embedding_provider,
    fake_mongo_client: FakeAsyncMongoClient,
) -> None:
    manual = tmp_path / "manual"
    manual.mkdir(parents=True)
    (manual / "combate.md").write_text("# Iniciativa\n\nSe tira 1d100.", encoding="utf-8")
    (manual / "viaje.txt").write_text("Reglas de viaje por caminos seguros.", encoding="utf-8")
    (manual / "arcane_spells.csv").write_text(
        "Nombre,Tipo de hechizo,Efecto\nChispa arcana,Truco,1d4 Arcano\n",
        encoding="utf-8",
    )

    fake_settings = Settings(
        qdrant_uri=":memory:",
        qdrant_collection="dmai_cli_test",
        mongo_uri="mongodb://localhost:27017",
        mongodb_agent_db="dmai_cli_db",
        ollama_base_url="http://localhost:11434",
        ollama_model="test-ollama-model",
        manual_dir=manual,
    )
    registry = DocumentRegistry(client=fake_mongo_client, db_name="dmai_cli_db")

    records = await ingest.ingest_manual_directory(
        manual,
        settings=fake_settings,
        client=qdrant_memory_client,
        embedding_provider=fake_embedding_provider,
        registry=registry,
    )
    assert len(records) == 3
    persisted = await registry.list_records()
    assert [r.doc_id for r in persisted] == ["arcane_spells", "combate", "viaje"]
    assert all(r.status == "indexed" and r.chunk_count >= 1 for r in persisted)

    # Verify CSV was NOT indexed into Qdrant
    qdrant_points, _ = qdrant_memory_client.scroll(collection_name="dmai_cli_test", limit=100)
    qdrant_doc_ids = {p.payload["doc_id"] for p in qdrant_points if p.payload}
    assert "combate" in qdrant_doc_ids
    assert "viaje" in qdrant_doc_ids
    assert "arcane_spells" not in qdrant_doc_ids

    # Verify spell CSV WAS uploaded to the unified 'spells' MongoDB collection
    csv_docs = fake_mongo_client["dmai_cli_db"]["spells"].docs
    assert len(csv_docs) == 1
    assert csv_docs[0]["Nombre"] == "Chispa arcana"
    assert csv_docs[0]["Efecto"] == "1d4 Arcano"
    assert csv_docs[0]["Escuela"] == "arcano"


def test_build_qdrant_client_passes_url_and_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class DummyQdrantClient:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    from dmai_agent.rag import qdrant_store

    monkeypatch.setattr(qdrant_store, "QdrantClient", DummyQdrantClient)
    qdrant_store.build_qdrant_client(
        qdrant_uri="https://example.cloud.qdrant.io",
        qdrant_api="secret-token",
    )

    assert captured == {
        "url": "https://example.cloud.qdrant.io",
        "api_key": "secret-token",
        "check_compatibility": False,
    }
