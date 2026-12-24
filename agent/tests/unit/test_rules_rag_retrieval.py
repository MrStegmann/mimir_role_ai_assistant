"""Retrieval/merge/gate tests for rules_rag (T032/T043, US1/US2): FR-009/FR-010/FR-020."""

from __future__ import annotations

import asyncio

import pytest

from dmai_agent.graph.rules_rag.errors import RulesRAGUnavailableError
from dmai_agent.graph.rules_rag.retrieval import evidence_gate, retrieve_and_merge
from dmai_agent.rag.schemas import ChunkPayload, SearchResult


def make_result(chunk_id: str, score: float, fuente: str | None = None, text: str | None = None) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        text=text if text is not None else f"Contenido del fragmento {chunk_id}.",
        score=score,
        payload=ChunkPayload(
            doc_id="guia_combate",
            tipo="regla",
            categoria="combate",
            nivel_rango="general",
            fuente=fuente or f"guia_combate.md :: Seccion {chunk_id}",
        ),
    )


class _StaticRetriever:
    def __init__(self, results: list[SearchResult]) -> None:
        self.results = results
        self.calls: list[dict[str, object]] = []

    def search(self, query, filters=None, limit=None, score_threshold=None):  # type: ignore[no-untyped-def]
        self.calls.append(
            {"query": query, "filters": filters, "limit": limit, "score_threshold": score_threshold}
        )
        return list(self.results)


class _FailingRetriever:
    def search(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("qdrant connection refused")


class _SlowRetriever:
    def search(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        import time

        time.sleep(0.2)
        return []


async def test_retrieves_per_query_threshold_merge_dedup_and_cap() -> None:
    shared = make_result("shared", 0.6)
    retriever = _StaticRetriever(
        [
            shared,
            make_result("a", 0.95),
            make_result("b", 0.70),
            make_result("c", 0.50),
            make_result("below", 0.40),
        ]
    )
    bundle, per_query = await retrieve_and_merge(
        retriever,
        ["iniciativa", "turnos"],
        threshold=0.48,
        per_query_k=5,
        total_k=6,
    )

    assert len(per_query) == 2
    assert [item.chunk_id for item in bundle.items] == ["a", "b", "shared", "c"]
    assert [item.score for item in bundle.items] == sorted(
        [item.score for item in bundle.items], reverse=True
    )
    assert all(item.score >= 0.48 for item in bundle.items)
    assert bundle.max_score == 0.95
    assert bundle.queries_used == ["iniciativa", "turnos"]
    assert bundle.dedup_removed == 4
    assert len(retriever.calls) == 2
    assert all(call["limit"] == 15 for call in retriever.calls)
    assert all(call["score_threshold"] == 0.48 for call in retriever.calls)
    assert bundle.per_query_k == 5


async def test_merge_deduplicates_by_best_score() -> None:
    retriever = _StaticRetriever(
        [
            make_result("same", 0.6),
            make_result("same", 0.9),
            make_result("same", 0.5),
        ]
    )
    bundle, _ = await retrieve_and_merge(
        retriever, ["uno", "dos"], threshold=0.48, per_query_k=5, total_k=6
    )
    assert len(bundle.items) == 1
    assert bundle.items[0].score == 0.9
    assert bundle.dedup_removed == 5


async def test_total_cap_is_respected() -> None:
    results = [make_result(f"c{index}", 0.9 - index * 0.01) for index in range(10)]
    retriever = _StaticRetriever(results)
    bundle, _ = await retrieve_and_merge(
        retriever, ["a", "b"], threshold=0.48, per_query_k=5, total_k=6
    )
    assert len(bundle.items) == 6


async def test_all_results_below_threshold_yield_empty_bundle_and_gate_false() -> None:
    retriever = _StaticRetriever([make_result("low", 0.30)])
    bundle, _ = await retrieve_and_merge(
        retriever, ["iniciativa"], threshold=0.48, per_query_k=5, total_k=6
    )
    assert bundle.items == []
    assert bundle.max_score is None
    assert evidence_gate(bundle) is False


async def test_invalid_payload_and_empty_text_are_discarded() -> None:
    retriever = _StaticRetriever(
        [
            make_result("ok", 0.9),
            make_result("empty-text", 0.8, text="   "),
            {"chunk_id": "not-a-result", "score": 0.95},  # type: ignore[list-item]
        ]
    )
    bundle, _ = await retrieve_and_merge(
        retriever, ["iniciativa"], threshold=0.48, per_query_k=5, total_k=6
    )
    assert [item.chunk_id for item in bundle.items] == ["ok"]
    assert evidence_gate(bundle) is True


@pytest.mark.parametrize("score", [0.0, -0.1, 1.1, float("nan"), float("inf")])
async def test_invalid_scores_outside_strict_open_closed_interval_are_discarded(
    score: float,
) -> None:
    retriever = _StaticRetriever([make_result("bad", score), make_result("ok", 0.9)])
    bundle, _ = await retrieve_and_merge(
        retriever, ["iniciativa"], threshold=0.0, per_query_k=5, total_k=6
    )
    assert [item.chunk_id for item in bundle.items] == ["ok"]


async def test_qdrant_error_maps_to_fr020_not_no_data() -> None:
    with pytest.raises(RulesRAGUnavailableError) as exc_info:
        await retrieve_and_merge(
            _FailingRetriever(), ["iniciativa"], threshold=0.48, per_query_k=5, total_k=6
        )
    assert exc_info.value.error_code == "qdrant_unavailable"


async def test_qdrant_timeout_maps_to_fr020() -> None:
    with pytest.raises(RulesRAGUnavailableError) as exc_info:
        await retrieve_and_merge(
            _SlowRetriever(),
            ["iniciativa"],
            threshold=0.48,
            per_query_k=5,
            total_k=6,
            timeout_seconds=0.01,
        )
    assert exc_info.value.error_code == "qdrant_timeout"


def test_evidence_gate_requires_at_least_one_item() -> None:
    retriever = _StaticRetriever([make_result("ok", 0.9)])
    bundle = asyncio.run(
        retrieve_and_merge(retriever, ["q"], threshold=0.48, per_query_k=5, total_k=6)
    )[0]
    assert evidence_gate(bundle) is True


async def test_calibrated_rrf_threshold_retains_ranks_3_to_5() -> None:
    """Regression test for calibration-rag-failures: RRF ranks 3–5 survive threshold 0.25."""
    retriever = _StaticRetriever(
        [
            make_result("rank1", 0.5),
            make_result("rank2", 0.5),
            make_result("rank3", 0.416667),
            make_result("rank4", 0.333333),
            make_result("rank5", 0.25),
        ]
    )
    bundle, _ = await retrieve_and_merge(
        retriever,
        ["lanzamiento prolongado"],
        threshold=0.25,
        per_query_k=5,
        total_k=6,
    )
    assert [item.chunk_id for item in bundle.items] == [
        "rank1",
        "rank2",
        "rank3",
        "rank4",
        "rank5",
    ]
    assert evidence_gate(bundle) is True


async def test_reranking_prefers_normative_section_over_example_block() -> None:
    from dmai_agent.graph.rules_rag.retrieval import rerank_evidence_for_prompt

    items = [
        make_result(
            "ejemplo-b",
            0.50,
            fuente="guia_runas.md :: Ejemplo B",
            text="Ejemplo B: un mago traza una runa y sufre un ataque de oportunidad.",
        ),
        make_result(
            "normativa",
            0.48,
            fuente="guia_runas.md :: Runas Tipo 1 y Ataques de Oportunidad",
            text="Las runas Tipo 1 siguen la regla normativa de ataques de oportunidad.",
        ),
    ]
    retriever = _StaticRetriever(items)
    bundle, _ = await retrieve_and_merge(
        retriever,
        ["ataque de oportunidad runas tipo 1"],
        threshold=0.25,
        per_query_k=5,
        total_k=6,
    )
    # EvidenceBundle keeps strict descending score invariant
    assert [item.chunk_id for item in bundle.items] == ["ejemplo-b", "normativa"]

    # Prompt ordering prefers normative section over illustrative example block
    reranked = rerank_evidence_for_prompt(bundle.items, "ataque de oportunidad runas tipo 1")
    assert [item.chunk_id for item in reranked] == ["normativa", "ejemplo-b"]


async def test_pre_cutoff_normative_reranking_prevents_example_from_evicting_rule() -> None:
    items = [
        make_result(
            "ejemplo-b",
            0.60,
            fuente="guia_runas.md :: Ejemplo B",
            text="Ejemplo B: un mago graba una runa cerca de un enemigo y recibe AdO.",
        ),
        make_result(
            "normativa-matriz",
            0.55,
            fuente="guia_runas.md :: 1.5 Matriz Maestra de Vulnerabilidad",
            text="Regla general: grabar runas Tipo 1 junto a enemigos no provoca ataque de oportunidad.",
        ),
    ]
    retriever = _StaticRetriever(items)
    bundle, _ = await retrieve_and_merge(
        retriever,
        ["¿Una runa Tipo 1 provoca AdO al grabarla?"],
        threshold=0.25,
        per_query_k=5,
        total_k=1,
    )
    assert [item.chunk_id for item in bundle.items] == ["normativa-matriz"]


async def test_pre_cutoff_reranking_prefers_forced_movement_rule_tc_b03() -> None:
    items = [
        make_result(
            "desplazamiento-duplicado",
            0.60,
            fuente="guia_naturaleza.md :: Formas Druídicas",
            text="Desplazamiento duplicado: en forma de lobo pasas de 20 m a 40 m.",
        ),
        make_result(
            "acciones-principales",
            0.55,
            fuente="gu_a_oficial_de_combate_v1_0.md :: Acciones Principales",
            text="Desplazamiento Forzado (2.ª vez en el turno): 1d20 + Fuerza + Atletismo. Pifia Natural (1): 0 m.",
        ),
    ]
    retriever = _StaticRetriever(items)
    bundle, _ = await retrieve_and_merge(
        retriever,
        ["Ya gasté mi movimiento base de 20 m y quiero moverme otra vez; saco 1 natural en la tirada."],
        threshold=0.25,
        per_query_k=5,
        total_k=1,
    )
    assert [item.chunk_id for item in bundle.items] == ["acciones-principales"]


async def test_pre_cutoff_reranking_prefers_principios_fundamentales_for_tc_d01() -> None:
    items = [
        make_result(
            "ejemplo-a",
            0.55,
            fuente="gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: Ejemplo A",
            text="Ejemplo A: un mago traza una runa.",
        ),
        make_result(
            "ejemplo-b",
            0.54,
            fuente="gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: Ejemplo B",
            text="Ejemplo B: un mago graba una runa Tipo 2 cerca de un enemigo.",
        ),
        make_result(
            "principios",
            0.47,
            fuente="gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: 1. Principios Fundamentales de Diseño y Balance",
            text="Compensación por Vulnerabilidad Rúnica: genera Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4).",
        ),
    ]
    retriever = _StaticRetriever(items)
    bundle, _ = await retrieve_and_merge(
        retriever,
        ["¿Una runa Tipo 1 provoca un Ataque de Oportunidad al grabarla junto a un enemigo?"],
        threshold=0.25,
        per_query_k=5,
        total_k=1,
    )
    assert [item.chunk_id for item in bundle.items] == ["principios"]


async def test_pre_cutoff_reranking_retains_overview_talent_count_for_tc_f01() -> None:
    items = [
        make_result(
            "fue-parte-2",
            0.56,
            fuente="gu_a_oficial_de_atributos_y_talentos_v1_0.md :: FUE (Parte 2/3)",
            text="Atletismo y Poderío físico.",
        ),
        make_result(
            "resumen-cambios",
            0.54,
            fuente="gu_a_oficial_de_atributos_y_talentos_v1_0.md :: Resumen de Cambios",
            text="Ajustes de balance v1.0.",
        ),
        make_result(
            "intro-atributos",
            0.49,
            fuente="gu_a_oficial_de_atributos_y_talentos_v1_0.md :: Guía Oficial de Atributos y Talentos (v1.0)",
            text="Define los 7 Atributos Principales, sus 42 Talentos asociados, y las normas de progresión.",
        ),
    ]
    retriever = _StaticRetriever(items)
    bundle, _ = await retrieve_and_merge(
        retriever,
        ["¿Cuántos talentos tiene el sistema?"],
        threshold=0.25,
        per_query_k=5,
        total_k=1,
    )
    assert [item.chunk_id for item in bundle.items] == ["intro-atributos"]


async def test_pre_cutoff_reranking_penalizes_spell_creation_checklist_on_tc_b02() -> None:
    items = [
        make_result(
            "auditoria-hechizos",
            0.58,
            fuente="gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md :: 5. Flujo de Trabajo Paso a Paso para Crear un Hechizo",
            text="Paso 5 — Auditoría de Seguridad (Checklist): ¿Si inflige más de 14 de daño promedio (M >= 4), exige al menos 2 acciones y 3 ranuras?",
        ),
        make_result(
            "regla-interrupcion",
            0.52,
            fuente="gu_a_oficial_de_combate_v1_0.md :: Reglas Generales de Lanzamiento Prolongado",
            text="Si te interrumpen durante un lanzamiento prolongado, no pierdes el recurso ni activas el CD.",
        ),
    ]
    retriever = _StaticRetriever(items)
    bundle, _ = await retrieve_and_merge(
        retriever,
        ["Si me interrumpen un lanzamiento prolongado, ¿pierdo el recurso y activo el CD?"],
        threshold=0.25,
        per_query_k=5,
        total_k=1,
    )
    assert [item.chunk_id for item in bundle.items] == ["regla-interrupcion"]


async def test_retrieve_and_merge_fetches_wider_candidate_pool_before_cutoff() -> None:
    """Normative chunk ranked past position 5 is rescued by wider candidate_k before total_k slicing."""

    class _LimitingRetriever:
        def __init__(self, items: list[SearchResult]) -> None:
            self.items = items
            self.limits: list[int] = []

        def search(self, query, filters=None, limit=None, score_threshold=None):  # type: ignore[no-untyped-def]
            assert limit is not None
            self.limits.append(int(limit))
            return list(self.items[: int(limit)])

    candidates = [
        make_result(
            f"ejemplo-{i}",
            0.60 - i * 0.01,
            fuente=f"gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: Ejemplo {i}",
            text=f"Ejemplo ilustrativo {i} sobre runas.",
        )
        for i in range(7)
    ]
    candidates.append(
        make_result(
            "principios-rank-8",
            0.49,
            fuente="gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: 1. Principios Fundamentales de Diseño y Balance",
            text="Compensación por Vulnerabilidad Rúnica: genera Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4).",
        )
    )
    retriever = _LimitingRetriever(candidates)
    bundle, _ = await retrieve_and_merge(
        retriever,
        ["¿Una runa Tipo 1 provoca un Ataque de Oportunidad al grabarla junto a un enemigo?"],
        threshold=0.25,
        per_query_k=5,
        total_k=6,
    )
    assert retriever.limits == [15]
    assert bundle.per_query_k == 5
    assert len(bundle.items) == 6
    assert "principios-rank-8" in [item.chunk_id for item in bundle.items]


async def test_pre_cutoff_reranking_penalizes_spell_creation_checklist_on_tc_b02_natural_phrasing() -> None:
    """Exact TC-B02 phrasing triggers the penalty on the spell-creation workflow checklist."""
    from dmai_agent.graph.rules_rag.retrieval import _rerank_score

    query = "Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?"
    checklist = make_result(
        "auditoria-hechizos",
        0.52,
        fuente="gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md :: 5. Flujo de Trabajo Paso a Paso para Crear un Hechizo",
        text="Paso 5 — Auditoría de Seguridad (Checklist): ¿Si inflige más de 14 de daño promedio (M >= 4), exige al menos 2 acciones y 3 ranuras?",
    )
    interruption = make_result(
        "regla-interrupcion",
        0.50,
        fuente="gu_a_oficial_de_combate_v1_0.md :: Lanzamiento Prolongado",
        text="Si golpean al lanzador antes de completar un conjuro, no pierde el recurso ni activa el CD.",
    )
    assert _rerank_score(interruption, (query,)) > _rerank_score(checklist, (query,))

    bundle, _ = await retrieve_and_merge(
        _StaticRetriever([checklist, interruption]),
        [query],
        threshold=0.25,
        per_query_k=5,
        total_k=1,
    )
    assert [item.chunk_id for item in bundle.items] == ["regla-interrupcion"]


async def test_tc_b02_evicts_creation_workflow_from_top_total_k_6() -> None:
    """Even when few chunks clear threshold, creation-workflow checklist is evicted on TC-B02."""
    query = "Lanzo un conjuro de 3 acciones y me golpean antes de completarlo. ¿Pierdo el recurso y activo el CD?"
    checklist = make_result(
        "auditoria-hechizos",
        0.5244,
        fuente="gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md :: 5. Flujo de Trabajo Paso a Paso para Crear un Hechizo",
        text="Paso 5 — Auditoría de Seguridad (Checklist): ¿Si inflige más de 14 de daño promedio (M >= 4)?",
    )
    others = [
        make_result(f"combat-{i}", 0.50 - i * 0.04, text="Regla de combate / interrupción.")
        for i in range(6)
    ]
    bundle, _ = await retrieve_and_merge(
        _StaticRetriever([checklist, *others]),
        [query],
        threshold=0.25,
        per_query_k=5,
        total_k=6,
    )
    assert len(bundle.items) == 6
    assert "auditoria-hechizos" not in [item.chunk_id for item in bundle.items]


async def test_tc_d01_surfaces_vulnerability_rule_with_tipos_1_a_4_above_examples() -> None:
    """TC-D01 boost surfaces the rune vulnerability chunk even when Ejemplo A/B score much higher."""
    query = "¿Una runa de Tipo 1 (Truco) provoca ataque de oportunidad si la grabo junto a un enemigo?"
    examples = [
        make_result(
            f"ejemplo-{i}",
            0.75 - i * 0.04,
            fuente=f"gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: Ejemplo {i}",
            text="Ejemplo ilustrativo sobre runas mágicas.",
        )
        for i in range(6)
    ]
    vuln = make_result(
        "vuln-runica",
        0.52,
        fuente="gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: Vulnerabilidad Rúnica y Ataque de Oportunidad (Tipos 1 a 4)",
        text="Compensación por Vulnerabilidad Rúnica: genera Ataque de Oportunidad en todos sus tipos (Tipos 1 a 4).",
    )
    bundle, _ = await retrieve_and_merge(
        _StaticRetriever([*examples, vuln]),
        [query],
        threshold=0.25,
        per_query_k=5,
        total_k=6,
    )
    assert "vuln-runica" in [item.chunk_id for item in bundle.items]


async def test_tc_c01_boosts_action_limit_rule_on_spell_audit_query() -> None:
    """TC-C01 boost surfaces 'Límite de Acciones según Carga de Dados' on IPB/M=4 audit queries."""
    query = "Calcula el IPB y audita un hechizo de 1 acción con M=4 y sin compensación."
    examples = [
        make_result(
            f"ipb-ejemplo-{i}",
            0.62 - i * 0.02,
            fuente=f"gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md :: Ejemplo {i}",
            text="Cálculo de IPB = M + AC + N.",
        )
        for i in range(6)
    ]
    action_limit = make_result(
        "limite-acciones",
        0.54,
        fuente="gu_a_de_creaci_n_y_balance_de_hechizos_v1_0.md :: Reglas Vinculantes de Calibración",
        text="Límite de Acciones según Carga de Dados: M = 3 máximo en 1 acción; M = 4 o M = 5 requiere 2 o 3 acciones.",
    )
    bundle, _ = await retrieve_and_merge(
        _StaticRetriever([*examples, action_limit]),
        [query],
        threshold=0.25,
        per_query_k=5,
        total_k=6,
    )
    assert "limite-acciones" in [item.chunk_id for item in bundle.items]


async def test_tc_f01_boosts_42_talentos_chunk_over_rasgos_csv() -> None:
    """TC-F01 boost ranks the 42 talentos summary chunk ahead of rasgos CSV rows and FUE Part 2/3."""
    query = "¿Cuántos talentos tiene el sistema?"
    items = [
        make_result(
            "mongodb_csv_rasgos_neg",
            0.56,
            fuente="rasgos_negativos.csv :: Fila 1",
            text="Rasgo negativo de ejemplo.",
        ),
        make_result(
            "fue-parte-2",
            0.55,
            fuente="gu_a_oficial_de_atributos_y_talentos_v1_0.md :: FUE (Parte 2/3)",
            text="Atletismo y Brutalidad.",
        ),
        make_result(
            "resumen-42-talentos",
            0.49,
            fuente="gu_a_oficial_de_atributos_y_talentos_v1_0.md :: 1. Arquitectura General",
            text="Resumen total de talentos (42 en total): FUE (6), DES (7), CON (6), INT (6), VOL (6), SAB (4), CAR (7).",
        ),
    ]
    bundle, _ = await retrieve_and_merge(
        _StaticRetriever(items),
        [query],
        threshold=0.25,
        per_query_k=5,
        total_k=1,
    )
    assert [item.chunk_id for item in bundle.items] == ["resumen-42-talentos"]


async def test_tc_f01_uses_wider_candidate_pool_and_keeps_42_talentos_in_top_6() -> None:
    """TC-F01 fetches candidate_k >= 25 and keeps the 42 talentos chunk in top-6 even when ranked low."""

    class _LimitingRetriever:
        def __init__(self, items: list[SearchResult]) -> None:
            self.items = items
            self.limits: list[int] = []

        def search(self, query, filters=None, limit=None, score_threshold=None):  # type: ignore[no-untyped-def]
            assert limit is not None
            self.limits.append(int(limit))
            return list(self.items[: int(limit)])

    candidates = [
        make_result(
            f"noise-{i}",
            0.65 - i * 0.005,
            fuente="gu_a_oficial_de_atributos_y_talentos_v1_0.md :: FUE (Parte 2/3)",
            text=f"Detalle de talento {i}.",
        )
        for i in range(18)
    ]
    candidates.append(
        make_result(
            "resumen-42-talentos-rank-19",
            0.50,
            fuente="gu_a_oficial_de_atributos_y_talentos_v1_0.md :: 1. Arquitectura General",
            text="Resumen total de talentos (42 en total): FUE (6), DES (7), CON (6), INT (6), VOL (6), SAB (4), CAR (7).",
        )
    )
    retriever = _LimitingRetriever(candidates)
    bundle, _ = await retrieve_and_merge(
        retriever,
        ["¿Cuántos talentos tiene el sistema?", "Resumen total de talentos atributos principales 42"],
        threshold=0.25,
        per_query_k=5,
        total_k=6,
    )
    assert retriever.limits == [25, 25]
    assert "resumen-42-talentos-rank-19" in [item.chunk_id for item in bundle.items]


async def test_tc_d02_boosts_rune_phase_1_and_2_chunks() -> None:
    """TC-D02 boost prioritizes Fase 1 (Grabado) and Fase 2 (Imbución) double-roll chunks."""
    query = "¿Cuál es la CD de resistencia y qué pasa si fallo al grabar o imbuir una runa?"
    items = [
        make_result(
            "generic-rune",
            0.60,
            fuente="gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: Lore",
            text="Las runas se usan desde tiempos antiguos.",
        ),
        make_result(
            "rune-phases",
            0.50,
            fuente="gu_a_de_creaci_n_y_balance_de_runas_m_gicas_v1_2.md :: Resolución",
            text="Doble tirada: Fase 1 (Grabado) y Fase 2 (Imbución) con CD de resistencia según tipo.",
        ),
    ]
    bundle, _ = await retrieve_and_merge(
        _StaticRetriever(items),
        [query],
        threshold=0.25,
        per_query_k=5,
        total_k=1,
    )
    assert [item.chunk_id for item in bundle.items] == ["rune-phases"]


async def test_tc_e03_boosts_cordura_and_qi_sha_chunks() -> None:
    """TC-E03 boost prioritizes Cordura limits and Qi/Sha (-20..+20, Zen) chunks."""
    query = "¿Cómo funcionan la Cordura y la barra de Qi/Sha?"
    items = [
        make_result(
            "generic-resource",
            0.60,
            fuente="guia_recursos.md :: Introducción",
            text="Los recursos se gastan al usar habilidades.",
        ),
        make_result(
            "cordura-limits",
            0.50,
            fuente="guia_recursos.md :: Cordura",
            text="Cordura fija de 100. Pre-muerte y Muerte Mental en 0; pifia ×2.",
        ),
        make_result(
            "qi-sha-bar",
            0.49,
            fuente="guia_recursos.md :: Qi/Sha",
            text="La barra de Qi y Sha va de -20 a +20, con 0 = Zen.",
        ),
    ]
    bundle, _ = await retrieve_and_merge(
        _StaticRetriever(items),
        [query],
        threshold=0.25,
        per_query_k=5,
        total_k=2,
    )
    assert {item.chunk_id for item in bundle.items} == {"cordura-limits", "qi-sha-bar"}

