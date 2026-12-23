"""Unit tests for list_manual_sources (CatalogInfoTool)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from dmai_agent.rag.schemas import DocumentRecord
from dmai_agent.tools.catalog_info_tool import (
    CatalogInfoTool,
    extract_public_version,
    format_manual_catalog_markdown,
)


class _FakeRegistry:
    def __init__(self, records: list[DocumentRecord] | None = None, exc: Exception | None = None) -> None:
        self._records = list(records or [])
        self._exc = exc

    async def list_records(self) -> list[DocumentRecord]:
        if self._exc is not None:
            raise self._exc
        return list(self._records)


@pytest.mark.asyncio
async def test_grouping_sorting_version_and_confidentiality() -> None:
    records = [
        DocumentRecord(
            doc_id="guia_luz_v2_0",
            filename="/secret/internal/path/Guia_Luz_v2.0.md",
            file_type="md",
            status="indexed",
            chunk_count=42,
            error_message=None,
        ),
        DocumentRecord(
            doc_id="notas_combate",
            filename="C:\\Users\\admin\\manual\\notas_combate.txt",
            file_type="txt",
            status="error",
            chunk_count=0,
            error_message="Traceback: internal mongo URI leaked",
        ),
        DocumentRecord(
            doc_id="arcane_spells",
            filename="/data/csv/arcane_spells.csv",
            file_type="csv",
            status="indexed",
            chunk_count=120,
            error_message=None,
        ),
    ]
    tool = CatalogInfoTool(registry=_FakeRegistry(records))
    resp, md = await tool.render_markdown()

    assert resp.error is None
    assert resp.total_sources == 3
    assert [e.doc_id for e in resp.narrative_documents] == ["guia_luz_v2_0", "notas_combate"]
    assert [e.doc_id for e in resp.tabular_catalogs] == ["arcane_spells"]

    assert resp.narrative_documents[0].version == "v2.0"
    assert resp.narrative_documents[1].version == "no especificada"
    assert resp.narrative_documents[1].status == "error"
    assert resp.tabular_catalogs[0].version == "no especificada"
    assert resp.tabular_catalogs[0].chunk_count == 120

    # Strict confidentiality check on both JSON and Markdown
    payload_json = await tool.execute()
    for forbidden in (
        "/secret/",
        "Guia_Luz_v2.0.md",
        "C:\\Users\\",
        "Traceback",
        "mongo URI",
        "filename",
        "error_message",
    ):
        assert forbidden not in payload_json
        assert forbidden not in md

    assert "**Documentos narrativos del manual**" in md
    assert "**Catálogos tabulares**" in md
    assert "no especificada" in md
    assert "estado: error" in md


@pytest.mark.asyncio
async def test_service_unavailable_on_registry_failure() -> None:
    tool = CatalogInfoTool(registry=_FakeRegistry(exc=RuntimeError("mongodb timeout")))
    resp = await tool.list_sources()
    assert resp.error == "service_unavailable"
    assert resp.total_sources == 0
    assert resp.message and "disponible" in resp.message.lower()

    md = format_manual_catalog_markdown(resp)
    assert "mongodb timeout" not in md
    assert "disponible" in md.lower()


@pytest.mark.asyncio
async def test_empty_catalog_response() -> None:
    tool = CatalogInfoTool(registry=_FakeRegistry([]))
    resp, md = await tool.render_markdown()
    assert resp.error is None
    assert resp.total_sources == 0
    assert "no hay fuentes" in md.lower()


def test_extract_public_version_uses_version_re() -> None:
    assert extract_public_version("guia_v1_0", "guia_v1.0.md") == "v1.0"
    assert extract_public_version("guia_luz_version_2_1", "") == "v2.1"
    assert extract_public_version("arcane_spells", "arcane_spells.csv") == "no especificada"


def test_tool_definition_schema() -> None:
    defs = CatalogInfoTool.get_tool_definitions()
    assert len(defs) == 1
    assert defs[0]["function"]["name"] == "list_manual_sources"
    assert json.dumps(defs)


@pytest.mark.asyncio
async def test_workflow_short_circuits_catalog_without_llm() -> None:
    from dmai_agent.graph.workflow import AgentWorkflow

    class _NoCallLLM:
        async def generate(self, *args: Any, **kwargs: Any) -> str:
            raise AssertionError("LLM must not be invoked for list_manual_sources")

    records = [
        DocumentRecord(
            doc_id="guia_combate_v1_0",
            filename="guia_combate_v1.0.md",
            file_type="md",
            status="indexed",
            chunk_count=15,
        )
    ]
    workflow = AgentWorkflow(
        retriever=object(),
        llm_client=_NoCallLLM(),  # type: ignore[arg-type]
        persistence=None,
        catalog_info_tool=CatalogInfoTool(registry=_FakeRegistry(records)),
    )
    out = await workflow.prepare_context(
        session_key="player:test",
        query="¿Qué manuales y fuentes tienes disponibles?",
    )
    assert out["llm_invoked"] is False
    assert out["decision"] == "llm_generated"
    assert "guia_combate_v1_0" in out["cutoff_message"]
    assert "guia_combate_v1.0.md" not in out["cutoff_message"]
