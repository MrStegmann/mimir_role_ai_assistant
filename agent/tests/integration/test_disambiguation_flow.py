"""Integration tests for multi-turn HITL intent disambiguation in AgentWorkflow."""

from __future__ import annotations

from typing import Any

import pytest

from dmai_agent.graph.workflow import AgentWorkflow
from dmai_agent.persistence.schemas import PendingDisambiguation
from dmai_agent.rag.schemas import ChunkPayload, SearchResult


class FakeRetriever:
    def __init__(self, docs: list[SearchResult] | None = None, fail: bool = False) -> None:
        self.docs = docs or []
        self.fail = fail
        self.calls: list[str] = []

    def search(self, query: str, filters: Any = None, limit: int = 5, score_threshold: float | None = None) -> list[SearchResult]:
        self.calls.append(query)
        if self.fail:
            raise RuntimeError("Qdrant unreachable")
        q = (query or "").lower()
        tokens = [t for t in q.split() if len(t) >= 4 and t not in {"explicame", "cuales", "como", "muestrame", "sobre", "para"}]
        return [d for d in self.docs if any(tok in (d.text + " " + d.payload.fuente).lower() for tok in tokens)]


class FakeCsvStore:
    def __init__(self, collections: dict[str, tuple[dict[str, Any], list[dict[str, Any]]]] | None = None, fail: bool = False) -> None:
        self.collections = collections or {}
        self.fail = fail
        self.search_calls: list[str] = []
        self.query_calls: list[tuple[str, str | None]] = []

    async def search_all_collections(
        self,
        *,
        search_text: str,
        limit_per_collection: int = 5,
        max_total: int = 15,
    ) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
        self.search_calls.append(search_text)
        if self.fail:
            raise RuntimeError("Mongo CSV unavailable")
        q = (search_text or "").lower()
        out: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
        for meta, rows in self.collections.values():
            matched = [r for r in rows if any(q in str(v).lower() for v in r.values())]
            if matched:
                out.append((meta, matched[:limit_per_collection]))
        return out[:max_total]

    async def query_collection(
        self,
        collection_name: str,
        *,
        search_text: str | None = None,
        filters: dict[str, str] | None = None,
        sort_by: str | None = None,
        sort_order: str = "desc",
        limit: int = 15,
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        self.query_calls.append((collection_name, search_text))
        entry = self.collections.get(collection_name)
        if entry is None:
            return None, []
        meta, rows = entry
        q = (search_text or "").lower()
        matched = [r for r in rows if not q or any(q in str(v).lower() for v in r.values())]
        return meta, matched[:limit]


class FakeCsvTool:
    def __init__(self, store: FakeCsvStore) -> None:
        self.store = store

    async def resolve_query_with_llm(self, llm_client: Any, query: str, **kwargs: Any) -> list[SearchResult]:
        return []


class FakeLLMClient:
    def __init__(self, reply: str = "La mecánica de Karma regula el equilibrio espiritual de los usuarios de Chi.") -> None:
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    async def generate(self, system_prompt: str, user_prompt: str, **kwargs: Any) -> str:
        self.calls.append((system_prompt, user_prompt))
        return self.reply


class FakePersistence:
    """In-memory isolated session persistence supporting pending_disambiguation."""

    def __init__(self) -> None:
        self.sessions: dict[str, dict[str, Any]] = {}

    async def load_session_context(self, session_key: str, window: int = 10):
        sess = self.sessions.get(session_key, {})
        return list(sess.get("recent_messages", [])), None, bool(sess.get("pending_reset_confirmation", False)), True

    async def get_pending_disambiguation(self, session_key: str):
        sess = self.sessions.get(session_key)
        if not sess:
            return None, True
        raw = sess.get("pending_disambiguation")
        if raw is None:
            return None, True
        return PendingDisambiguation.model_validate(raw), True

    async def save_turn(
        self,
        session_key: str,
        user_query: str,
        assistant_response: str,
        sources: list[str],
        character_sheet: Any = None,
        pending_reset_confirmation: bool = False,
        window: int = 10,
        pending_disambiguation: Any = None,
    ) -> bool:
        sess = self.sessions.setdefault(
            session_key,
            {"recent_messages": [], "pending_reset_confirmation": False, "pending_disambiguation": None},
        )
        sess["pending_reset_confirmation"] = pending_reset_confirmation
        if pending_disambiguation is None:
            sess["pending_disambiguation"] = None
        elif isinstance(pending_disambiguation, PendingDisambiguation):
            sess["pending_disambiguation"] = pending_disambiguation.model_dump(mode="python")
        return True

    async def archive_and_reset_character(self, session_key: str):
        sess = self.sessions.get(session_key)
        if sess is not None:
            sess["pending_disambiguation"] = None
            sess["pending_reset_confirmation"] = False
        return None


def _build_workflow(
    *,
    qdrant_fail: bool = False,
    csv_fail: bool = False,
    extra_docs: list[SearchResult] | None = None,
    extra_spells: list[dict[str, Any]] | None = None,
):
    docs = [
        SearchResult(
            chunk_id="rule_karma",
            score=0.9,
            text="Los usuarios de Chi acumulan Karma según sus acciones.",
            payload=ChunkPayload(
                doc_id="manual_reglas",
                tipo="regla",
                categoria="reglas_sistema",
                nivel_rango="general",
                fuente="manual_reglas.md :: Karma de los usuarios de Chi",
            ),
        ),
        SearchResult(
            chunk_id="rule_iniciativa",
            score=0.88,
            text="La iniciativa determina el orden de turno en combate.",
            payload=ChunkPayload(
                doc_id="manual_reglas",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente="manual_reglas.md :: Iniciativa",
            ),
        ),
        SearchResult(
            chunk_id="rule_caida",
            score=0.87,
            text="El daño por caída aumenta con la altura en metros.",
            payload=ChunkPayload(
                doc_id="manual_reglas",
                tipo="regla",
                categoria="combate",
                nivel_rango="general",
                fuente="manual_reglas.md :: Daño por caída",
            ),
        ),
    ] + (extra_docs or [])

    spells_meta = {
        "collection_name": "spells",
        "filename": "spells.csv",
        "columns": ["Nombre", "Escuela", "Tipo de hechizo", "Maná", "Turnos", "Enfriamiento", "Canalizable", "Efecto"],
    }
    spells_rows = [
        {
            "Nombre": "Toque de Karma",
            "Escuela": "Chi",
            "Tipo de hechizo": "Básico",
            "Maná": "30",
            "Turnos": "0",
            "Enfriamiento": "2",
            "Canalizable": "No",
            "Efecto": "Inflige daño equivalente al desequilibrio kármico.",
        }
    ] + (extra_spells or [])

    retriever = FakeRetriever(docs=docs, fail=qdrant_fail)
    csv_store = FakeCsvStore(collections={"spells": (spells_meta, spells_rows)}, fail=csv_fail)
    csv_tool = FakeCsvTool(csv_store)
    llm = FakeLLMClient()
    persistence = FakePersistence()
    wf = AgentWorkflow(
        retriever=retriever,
        llm_client=llm,
        persistence=persistence,
        csv_tool=csv_tool,
        score_threshold=0.015,
    )
    return wf, retriever, csv_store, llm, persistence


# --- US1 + US2: 2-turn HITL happy paths ---


@pytest.mark.asyncio
async def test_two_turn_disambiguation_resolves_to_rules_only() -> None:
    wf, retriever, csv_store, llm, persistence = _build_workflow()
    sk = "discord:thread:1001"

    turn1 = await wf.ainvoke(sk, "explícame el karma")
    assert turn1["decision"] == "disambiguation_requested"
    assert turn1["sources"] == []
    assert turn1["llm_invoked"] is False
    assert "Toque de Karma" in turn1["response"]
    assert "30" not in turn1["response"]
    assert persistence.sessions[sk]["pending_disambiguation"] is not None

    csv_store.query_calls.clear()
    turn2 = await wf.ainvoke(sk, "Sobre la mecánica")
    assert turn2["decision"] == "llm_generated"
    assert turn2["llm_invoked"] is True
    assert csv_store.query_calls == []
    assert persistence.sessions[sk]["pending_disambiguation"] is None
    assert "Karma" in turn2["response"]

    # Turn 3 runs cleanly with no stale pending state
    turn3 = await wf.ainvoke(sk, "¿cuáles son las reglas de iniciativa?")
    assert turn3["decision"] == "llm_generated"
    assert persistence.sessions[sk]["pending_disambiguation"] is None


@pytest.mark.asyncio
async def test_two_turn_disambiguation_resolves_to_spell_only() -> None:
    wf, retriever, csv_store, llm, persistence = _build_workflow()
    sk = "discord:thread:1002"

    turn1 = await wf.ainvoke(sk, "explícame el karma")
    assert turn1["decision"] == "disambiguation_requested"

    retriever.calls.clear()
    llm.calls.clear()
    turn2 = await wf.ainvoke(sk, "El hechizo")
    assert turn2["decision"] == "llm_generated"
    assert turn2["llm_invoked"] is False
    assert retriever.calls == []
    assert llm.calls == []
    assert "Toque de Karma" in turn2["response"]
    assert persistence.sessions[sk]["pending_disambiguation"] is None


@pytest.mark.asyncio
async def test_two_turn_disambiguation_resolves_to_both_separated() -> None:
    wf, _retriever, _csv_store, _llm, persistence = _build_workflow()
    sk = "discord:thread:1003"

    turn1 = await wf.ainvoke(sk, "explícame el karma")
    assert turn1["decision"] == "disambiguation_requested"

    turn2 = await wf.ainvoke(sk, "ambas")
    assert "### Reglas y mecánicas del manual" in turn2["response"]
    assert "### Hechizo / habilidad" in turn2["response"]
    assert "Toque de Karma" in turn2["response"]
    assert persistence.sessions[sk]["pending_disambiguation"] is None


@pytest.mark.asyncio
async def test_prepare_context_dual_mode_disambiguation() -> None:
    wf, _retriever, _csv_store, _llm, persistence = _build_workflow()
    sk = "admin:session-ctx"

    ctx1 = await wf.prepare_context(sk, "explícame el karma")
    assert ctx1["decision"] == "disambiguation_requested"
    assert ctx1["allow_llm"] is False
    assert ctx1["sources"] == []
    assert ctx1["cutoff_message"]

    ctx2 = await wf.prepare_context(sk, "El hechizo")
    assert ctx2["allow_llm"] is False
    assert "Toque de Karma" in (ctx2["cutoff_message"] or "")
    assert persistence.sessions[sk]["pending_disambiguation"] is None


# --- US3: Unambiguous bypass ---


@pytest.mark.asyncio
async def test_unambiguous_queries_bypass_disambiguation() -> None:
    wf, _retriever, _csv_store, _llm, _persistence = _build_workflow(
        extra_spells=[
            {"Nombre": "Fuego Solar", "Escuela": "Luz", "Tipo de hechizo": "Básico", "Maná": "10", "Turnos": "0", "Enfriamiento": "1", "Canalizable": "No", "Efecto": "Luz."},
            {"Nombre": "Fuego Lunar", "Escuela": "Elune", "Tipo de hechizo": "Básico", "Maná": "10", "Turnos": "0", "Enfriamiento": "1", "Canalizable": "No", "Efecto": "Luna."},
        ]
    )

    r_explicit_spell = await wf.ainvoke("discord:thread:2001", "muéstrame el hechizo Toque de Karma")
    assert r_explicit_spell["decision"] != "disambiguation_requested"

    r_explicit_rules = await wf.ainvoke("discord:thread:2002", "¿cuáles son las reglas de iniciativa?")
    assert r_explicit_rules["decision"] != "disambiguation_requested"

    # Multiple spells, zero rule matches -> no disambiguation
    r_multi_spell = await wf.ainvoke("discord:thread:2003", "explícame el fuego")
    assert r_multi_spell["decision"] != "disambiguation_requested"

    # Zero matches in both sources -> no_data_cutoff
    r_unknown = await wf.ainvoke("discord:thread:2004", "explícame la teleportacion cuantica")
    assert r_unknown["decision"] == "no_data_cutoff"

    # Greeting & out-of-domain
    r_greet = await wf.ainvoke("discord:thread:2005", "hola")
    assert r_greet["decision"] != "disambiguation_requested"

    r_ood = await wf.ainvoke("discord:thread:2006", "dame una receta de pizza")
    assert r_ood["decision"] == "out_of_domain_cutoff"


# --- US4: Isolation, cancel, retry limit, topic switch, reset & probe failure ---


@pytest.mark.asyncio
async def test_session_isolation_between_concurrent_sessions() -> None:
    wf, _retriever, _csv_store, _llm, persistence = _build_workflow()
    sk_a = "discord:thread:3001"
    sk_b = "discord:thread:3002"

    t_a1 = await wf.ainvoke(sk_a, "explícame el karma")
    assert t_a1["decision"] == "disambiguation_requested"
    assert persistence.sessions[sk_a]["pending_disambiguation"] is not None
    assert persistence.sessions.get(sk_b, {}).get("pending_disambiguation") is None

    # Session B asks an unrelated question and does not inherit Session A's pending state
    t_b1 = await wf.ainvoke(sk_b, "¿cuáles son las reglas de iniciativa?")
    assert t_b1["decision"] == "llm_generated"
    assert persistence.sessions[sk_a]["pending_disambiguation"] is not None


@pytest.mark.asyncio
async def test_cancel_clears_pending_disambiguation() -> None:
    wf, _retriever, _csv_store, _llm, persistence = _build_workflow()
    sk = "discord:thread:3003"

    await wf.ainvoke(sk, "explícame el karma")
    cancelled = await wf.ainvoke(sk, "cancelar")
    assert cancelled["decision"] == "disambiguation_cancelled"
    assert cancelled["sources"] == []
    assert cancelled["llm_invoked"] is False
    assert persistence.sessions[sk]["pending_disambiguation"] is None


@pytest.mark.asyncio
async def test_ambiguous_reply_retries_once_then_clears() -> None:
    wf, _retriever, _csv_store, _llm, persistence = _build_workflow()
    sk = "discord:thread:3004"

    await wf.ainvoke(sk, "explícame el karma")
    retry1 = await wf.ainvoke(sk, "no sé, tú dime")
    assert retry1["decision"] == "disambiguation_requested"
    assert persistence.sessions[sk]["pending_disambiguation"]["retry_count"] == 1

    retry2 = await wf.ainvoke(sk, "no sé, tú dime")
    assert retry2["decision"] == "disambiguation_cancelled"
    assert persistence.sessions[sk]["pending_disambiguation"] is None


@pytest.mark.asyncio
async def test_new_topic_overrides_pending_disambiguation() -> None:
    wf, _retriever, _csv_store, _llm, persistence = _build_workflow()
    sk = "discord:thread:3005"

    await wf.ainvoke(sk, "explícame el karma")
    res = await wf.ainvoke(sk, "¿cómo se calcula el daño por caída?")
    assert res["decision"] == "llm_generated"
    assert persistence.sessions[sk]["pending_disambiguation"] is None


@pytest.mark.asyncio
async def test_archive_and_reset_clears_pending_disambiguation() -> None:
    wf, _retriever, _csv_store, _llm, persistence = _build_workflow()
    sk = "discord:thread:3006"

    await wf.ainvoke(sk, "explícame el karma")
    assert persistence.sessions[sk]["pending_disambiguation"] is not None

    await persistence.archive_and_reset_character(sk)
    assert persistence.sessions[sk]["pending_disambiguation"] is None


@pytest.mark.asyncio
async def test_probe_failure_returns_temporary_unavailable() -> None:
    wf, _retriever, _csv_store, _llm, _persistence = _build_workflow(csv_fail=True)
    res = await wf.ainvoke("discord:thread:3007", "explícame el karma")
    assert res["decision"] == "temporary_unavailable"
    assert res["sources"] == []
    assert res["llm_invoked"] is False
