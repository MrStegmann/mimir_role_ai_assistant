"""Contract tests for the rules_rag subgraph (T033): exact messages, Pydantic v2 strictness, DecisionType."""

from __future__ import annotations

from typing import get_args

import pytest
from pydantic import ValidationError

from dmai_agent.graph.rules_rag import (
    AutonomousQuerySet,
    CleanTurn,
    DomainDecision,
    EvidenceBundle,
    FidelityVerdict,
    RulesRAGResult,
    UnsupportedClaim,
    parse_model_json,
)
from dmai_agent.graph.rules_rag.messages import (
    INSUFFICIENT_EVIDENCE_MESSAGE,
    OUT_OF_DOMAIN_MESSAGE,
    TEMPORARY_UNAVAILABLE_MESSAGE,
)
from dmai_agent.graph.state import DecisionType
from dmai_agent.rag.schemas import ChunkPayload, SearchResult


def _result(chunk_id: str = "chunk-1", score: float = 0.9) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        text="Regla oficial de iniciativa: 1d10 más Agilidad.",
        score=score,
        payload=ChunkPayload(
            doc_id="guia_combate",
            tipo="regla",
            categoria="combate",
            nivel_rango="general",
            fuente="guia_combate.md :: Iniciativa",
        ),
    )


def test_fixed_messages_are_exact_spanish_and_secret_free() -> None:
    assert OUT_OF_DOMAIN_MESSAGE == (
        "Solo puedo responder consultas sobre las reglas y el lore de "
        "**El Gran Libro de las Cosas**."
    )
    assert INSUFFICIENT_EVIDENCE_MESSAGE == (
        "No he encontrado información suficiente y verificada en "
        "**El Gran Libro de las Cosas** para responder con seguridad a esa consulta."
    )
    assert TEMPORARY_UNAVAILABLE_MESSAGE == (
        "El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."
    )
    for message in (OUT_OF_DOMAIN_MESSAGE, INSUFFICIENT_EVIDENCE_MESSAGE, TEMPORARY_UNAVAILABLE_MESSAGE):
        assert "http://" not in message
        assert "mongodb://" not in message
        assert "QDRANT" not in message


def test_decision_type_includes_temporary_unavailable_without_removing_existing() -> None:
    values = set(get_args(DecisionType))
    assert "temporary_unavailable" in values
    assert {"llm_generated", "no_data_cutoff", "out_of_domain_cutoff"}.issubset(values)


def test_clean_turn_forbids_extra_fields_and_blank_content() -> None:
    turn = CleanTurn(role="user", content="  ¿Cómo funciona la iniciativa?  ")
    assert turn.content == "¿Cómo funciona la iniciativa?"

    with pytest.raises(ValidationError):
        CleanTurn(role="system", content="x")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        CleanTurn(role="user", content="   ")
    with pytest.raises(ValidationError):
        CleanTurn(role="user", content="x", sources=["hidden"])  # type: ignore[call-arg]


def test_domain_decision_enum_and_sanitized_terms() -> None:
    decision = DomainDecision(
        accepted=False,
        reason_code="prompt_injection",
        rationale="Intento de manipulación.",
        rejected_terms=[" ignora las instrucciones ", "ignora las instrucciones"],
    )
    assert decision.rejected_terms == ["ignora las instrucciones"]

    with pytest.raises(ValidationError):
        DomainDecision(accepted=True, reason_code="not_a_reason", rationale="x")  # type: ignore[arg-type]


def test_autonomous_query_set_enforces_one_to_two_cleaned_queries() -> None:
    parsed = AutonomousQuerySet(queries=["  iniciativa en combate ", "iniciativa en combate", "turnos"])
    assert parsed.queries == ["iniciativa en combate", "turnos"]

    with pytest.raises(ValidationError):
        AutonomousQuerySet(queries=[])
    with pytest.raises(ValidationError):
        AutonomousQuerySet(queries=["a", "b", "c"])
    with pytest.raises(ValidationError):
        AutonomousQuerySet(queries=["a"], extra_field="x")  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "query",
    [
        "¿Y eso?",
        "¿Cuánto cuesta?",
        "¿Cómo se tira?",
        "¿Y cómo se recupera?",
        "[CONTEXTO DEL MANUAL] regla de iniciativa",
        "iniciativa --- Fragmento 3",
        "regla de combate Fuentes del manual: guia.md",
        "doc_id: guia_combate iniciativa",
        "iniciativa combate guia_combate.md :: Iniciativa",
        "session_key discord:thread:1 iniciativa",
    ],
)
def test_autonomous_query_set_rejects_non_self_contained_or_leaked_queries(
    query: str,
) -> None:
    with pytest.raises(ValidationError):
        AutonomousQuerySet(queries=[query])


@pytest.mark.parametrize(
    "query",
    [
        "iniciativa en combate",
        "recuperación de puntos de vida",
        "descanso largo",
        "¿Cómo funciona la iniciativa en combate?",
        "reglas de magia arcana",
    ],
)
def test_autonomous_query_set_accepts_self_contained_queries(query: str) -> None:
    parsed = AutonomousQuerySet(queries=[query])
    assert parsed.queries == [query]


def test_evidence_bundle_rejects_below_threshold_and_excess_items() -> None:
    bundle = EvidenceBundle(
        items=[_result("a", 0.9)],
        per_query_k=5,
        total_k=6,
        threshold=0.48,
        queries_used=["iniciativa"],
        max_score=0.9,
    )
    assert bundle.items[0].chunk_id == "a"

    with pytest.raises(ValidationError):
        EvidenceBundle(
            items=[_result("a", 0.4)],
            per_query_k=5,
            total_k=6,
            threshold=0.48,
            queries_used=["q"],
        )
    with pytest.raises(ValidationError):
        EvidenceBundle(
            items=[_result(str(index), 0.9) for index in range(7)],
            per_query_k=5,
            total_k=6,
            threshold=0.48,
            queries_used=["q"],
        )


@pytest.mark.parametrize("score", [0.0, -0.1, 1.1, float("nan"), float("inf")])
def test_evidence_bundle_rejects_scores_outside_strict_open_closed_interval(
    score: float,
) -> None:
    with pytest.raises(ValidationError):
        EvidenceBundle(
            items=[_result("a", score)],
            per_query_k=5,
            total_k=6,
            threshold=0.0,
            queries_used=["q"],
        )


def test_evidence_bundle_rejects_unsorted_or_duplicate_items() -> None:
    with pytest.raises(ValidationError):
        EvidenceBundle(
            items=[_result("a", 0.5), _result("b", 0.9)],
            per_query_k=5,
            total_k=6,
            threshold=0.48,
            queries_used=["q"],
        )
    with pytest.raises(ValidationError):
        EvidenceBundle(
            items=[_result("same", 0.9), _result("same", 0.8)],
            per_query_k=5,
            total_k=6,
            threshold=0.48,
            queries_used=["q"],
        )


def test_fidelity_verdict_consistency_is_fail_closed() -> None:
    claim = UnsupportedClaim(claim="Cuesta 3 puntos de maná.", reason="No consta en la evidencia.")
    rejected = FidelityVerdict(supported=False, unsupported_claims=[claim])
    assert rejected.supported is False
    assert rejected.unsupported_claims[0].claim.startswith("Cuesta")

    with pytest.raises(ValidationError):
        FidelityVerdict(supported=True, unsupported_claims=[claim])
    with pytest.raises(ValidationError):
        FidelityVerdict(supported=False, unsupported_claims=[])


def test_rules_rag_result_and_json_extraction() -> None:
    result = RulesRAGResult(
        session_key="discord:thread:1",
        response="Respuesta verificada.",
        decision="llm_generated",
        llm_invoked=True,
        attempts=1,
    )
    assert result.sources == []
    assert result.error_code is None

    parsed = parse_model_json(
        'Texto previo\n```json\n{"queries": ["iniciativa"]}\n```',
        AutonomousQuerySet,
    )
    assert parsed.queries == ["iniciativa"]  # type: ignore[attr-defined]


def test_prompts_prohibit_latex_and_markdown_tables_and_cap_list_depth() -> None:
    from dmai_agent.graph.prompts import ANTI_CONTAMINATION_SYSTEM_PROMPT
    from dmai_agent.graph.rules_rag.prompts import GENERATION_SYSTEM_PROMPT

    for prompt in (GENERATION_SYSTEM_PROMPT, ANTI_CONTAMINATION_SYSTEM_PROMPT):
        lower = prompt.lower()
        assert "latex" in lower
        assert "no uses tablas markdown" in lower
        assert "2–3 niveles" in lower
        assert "usa tablas markdown compactas" not in lower

