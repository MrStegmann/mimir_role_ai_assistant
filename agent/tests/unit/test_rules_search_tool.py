"""Unit tests for search_rules_manual (RulesSearchTool) and filtered retrieve_and_merge."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from dmai_agent.graph.rules_rag.retrieval import retrieve_and_merge
from dmai_agent.rag.schemas import ChunkPayload, SearchFilter, SearchResult
from dmai_agent.tools.rules_search_tool import RulesSearchTool, infer_rules_filter


def _make_result(
    chunk_id: str,
    text: str,
    *,
    doc_id: str = "guia_combate",
    tipo: str = "regla",
    categoria: str = "combate",
    fuente: str = "combate.md :: Matriz de reglas",
    score: float = 0.8,
) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        text=text,
        score=score,
        payload=ChunkPayload(
            doc_id=doc_id,
            tipo=tipo,  # type: ignore[arg-type]
            categoria=categoria,  # type: ignore[arg-type]
            nivel_rango="general",
            fuente=fuente,
        ),
    )


class _FakeRetriever:
    def __init__(self, responses: list[list[SearchResult]] | None = None, exc: Exception | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self._responses = list(responses or [])
        self._exc = exc

    def search(
        self,
        *,
        query: str,
        filters: SearchFilter | None = None,
        limit: int = 5,
        score_threshold: float | None = None,
    ) -> list[SearchResult]:
        self.calls.append(
            {
                "query": query,
                "filters": filters,
                "limit": limit,
                "score_threshold": score_threshold,
            }
        )
        if self._exc is not None:
            raise self._exc
        if self._responses:
            return self._responses.pop(0)
        return []


def test_tool_definition_schema() -> None:
    defs = RulesSearchTool.get_tool_definitions()
    assert len(defs) == 1
    assert defs[0]["function"]["name"] == "search_rules_manual"
    assert "query" in defs[0]["function"]["parameters"]["properties"]


@pytest.mark.asyncio
async def test_valid_filters_passed_to_retriever() -> None:
    expected = [_make_result("c1", "Matriz normativa de vulnerabilidad rúnica.")]
    retriever = _FakeRetriever([expected])
    tool = RulesSearchTool(retriever=retriever, score_threshold=0.4)

    resp = await tool.search(
        {
            "query": "vulnerabilidad runica ataque de oportunidad",
            "tipo": "regla",
            "categoria": "combate",
            "doc_id": "guia_combate",
            "top_k": 4,
            "filter_source": "explicit",
        }
    )

    assert resp.error is None
    assert resp.broadened_fallback is False
    assert resp.total_returned == 1
    assert resp.applied_filters == {
        "tipo": "regla",
        "categoria": "combate",
        "doc_id": "guia_combate",
    }
    assert len(retriever.calls) == 1
    call_filter = retriever.calls[0]["filters"]
    assert isinstance(call_filter, SearchFilter)
    assert call_filter.tipo == "regla"
    assert call_filter.categoria == "combate"
    assert call_filter.doc_id == "guia_combate"
    assert retriever.calls[0]["limit"] == 4


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_payload",
    [
        {"query": "combate", "tipo": "inexistente"},
        {"query": "combate", "categoria": "otra_categoria"},
        {"query": "combate", "doc_id": "INVALID-DOC!"},
        {"query": "   "},
        {"query": "combate", "top_k": 99},
    ],
)
async def test_invalid_filter_rejected_without_calling_qdrant(bad_payload: dict[str, Any]) -> None:
    retriever = _FakeRetriever()
    tool = RulesSearchTool(retriever=retriever)

    resp = await tool.search(bad_payload)

    assert resp.error == "invalid_filter"
    assert resp.results == []
    assert resp.total_returned == 0
    assert resp.message
    assert retriever.calls == []


@pytest.mark.asyncio
async def test_inferred_filter_zero_matches_retries_once_unfiltered() -> None:
    fallback_hit = _make_result("c2", "Regla encontrada tras ampliar búsqueda.")
    retriever = _FakeRetriever([[], [fallback_hit]])
    tool = RulesSearchTool(retriever=retriever)

    resp = await tool.search(
        {
            "query": "interrupcion de canalizacion en combate",
            "tipo": "regla",
            "filter_source": "inferred",
        }
    )

    assert resp.error is None
    assert resp.broadened_fallback is True
    assert resp.applied_filters == {}
    assert resp.total_returned == 1
    assert resp.message and "amplió" in resp.message.lower()
    assert len(retriever.calls) == 2
    assert retriever.calls[0]["filters"] is not None
    assert retriever.calls[1]["filters"] is None


@pytest.mark.asyncio
async def test_explicit_filter_zero_matches_does_not_retry() -> None:
    retriever = _FakeRetriever([[]])
    tool = RulesSearchTool(retriever=retriever)

    resp = await tool.search(
        {
            "query": "consulta sin coincidencias",
            "tipo": "hechizo",
            "filter_source": "explicit",
        }
    )

    assert resp.error is None
    assert resp.broadened_fallback is False
    assert resp.results == []
    assert resp.total_returned == 0
    assert len(retriever.calls) == 1


@pytest.mark.asyncio
async def test_service_unavailable_distinguished_from_empty_results() -> None:
    retriever = _FakeRetriever(exc=RuntimeError("qdrant down"))
    tool = RulesSearchTool(retriever=retriever)

    resp = await tool.search({"query": "iniciativa", "tipo": "regla"})

    assert resp.error == "service_unavailable"
    assert resp.results == []
    assert resp.message and "disponible" in resp.message.lower()


@pytest.mark.asyncio
async def test_service_unavailable_on_timeout() -> None:
    class _SlowRetriever:
        def search(self, **_: Any) -> list[SearchResult]:
            import time

            time.sleep(0.2)
            return []

    tool = RulesSearchTool(retriever=_SlowRetriever(), timeout_seconds=0.05)
    resp = await tool.search({"query": "combate"})
    assert resp.error == "service_unavailable"


@pytest.mark.asyncio
async def test_execute_returns_json_and_handles_non_dict() -> None:
    tool = RulesSearchTool(retriever=_FakeRetriever())
    raw = await tool.execute("not-a-dict")
    parsed = json.loads(raw)
    assert parsed["error"] == "invalid_filter"


def test_infer_rules_filter_normative_vs_example_and_creation() -> None:
    f_interrupt = infer_rules_filter("¿Qué pasa si me interrumpen una canalización en combate?")
    assert f_interrupt is not None and f_interrupt.tipo == "regla"

    f_ado = infer_rules_filter("¿Cómo funciona el ataque de oportunidad y la vulnerabilidad rúnica?")
    assert f_ado is not None and f_ado.tipo == "regla"

    assert infer_rules_filter("Dame un ejemplo de combate") is None
    assert infer_rules_filter("¿Cómo crear un hechizo y auditar su balance IPB?") is None


@pytest.mark.asyncio
async def test_retrieve_and_merge_inferred_single_fallback_and_explicit_strict() -> None:
    hit = _make_result("c_ok", "Regla normativa de interrupción.", score=0.85)

    # Inferred: retries once unfiltered
    r_inf = _FakeRetriever([[], [hit]])
    broadened: list[bool] = []
    bundle, _ = await retrieve_and_merge(
        r_inf,
        ["interrupcion combate"],
        threshold=0.5,
        filters=SearchFilter(tipo="regla"),
        filter_source="inferred",
        broadened_out=broadened,
    )
    assert len(bundle.items) == 1
    assert broadened == [True]
    assert len(r_inf.calls) == 2
    assert r_inf.calls[0]["filters"] == SearchFilter(tipo="regla")
    assert r_inf.calls[1]["filters"] is None

    # Explicit: never retries
    r_exp = _FakeRetriever([[]])
    broadened_exp: list[bool] = []
    bundle_exp, _ = await retrieve_and_merge(
        r_exp,
        ["interrupcion combate"],
        threshold=0.5,
        filters=SearchFilter(tipo="regla"),
        filter_source="explicit",
        broadened_out=broadened_exp,
    )
    assert bundle_exp.items == []
    assert broadened_exp == []
    assert len(r_exp.calls) == 1
