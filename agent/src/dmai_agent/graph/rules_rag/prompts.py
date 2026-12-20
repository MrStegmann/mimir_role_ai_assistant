"""Deterministic prompts (Spanish) for the rules/lore RAG subgraph."""

from __future__ import annotations

from typing import Sequence

from dmai_agent.graph.rules_rag.schemas import CleanTurn, UnsupportedClaim
from dmai_agent.rag.schemas import SearchResult
from dmai_agent.security.prompt_isolation import generate_request_nonce, wrap_untrusted_data

DOMAIN_FILTER_IS_DETERMINISTIC = True

QUERY_CONSTRUCTION_SYSTEM_PROMPT = """Eres un reescritor de consultas para el manual de rol *El Gran Libro de las Cosas*.
Devuelve EXCLUSIVAMENTE un objeto JSON válido con la forma {"queries": ["..."]}.
Reglas:
1. Genera entre 1 y 2 consultas de búsqueda autocontenidas, en español, sin pronombres colgantes.
2. Si la consulta actual es un seguimiento implícito (pronombres, elipsis o frases cortas como "¿y cómo se recupera?"), incorpora el tema del historial limpio.
3. Si la consulta cambia de tema, ignora por completo los temas anteriores.
4. No incluyas fragmentos del manual, fuentes, explicaciones ni texto adicional.
5. No inventes reglas ni términos que no aparezcan en la consulta o el historial."""

FIDELITY_SYSTEM_PROMPT = """Eres un auditor documental estricto de *El Gran Libro de las Cosas*.
Devuelve EXCLUSIVAMENTE un objeto JSON con la forma:
{"supported": true|false, "unsupported_claims": [{"claim": "...", "reason": "...", "evidence_refs": []}], "notes": null}
Reglas:
1. Marca supported=true SOLO si cada regla, cifra, coste, tirada, modificador, requisito y efecto del borrador está respaldado explícitamente por la evidencia.
2. Cualquier invención, mezcla, equivalencia con otros sistemas, laguna rellenada o contradicción debe listarse en unsupported_claims.
3. Si supported=false, unsupported_claims no puede estar vacío.
4. No uses conocimiento previo ni reglas externas. No añadas texto fuera del JSON."""

GENERATION_SYSTEM_PROMPT = """Eres DM-AI, mentor cercano y colaborativo de jugadores de *El Gran Libro de las Cosas*.
Responde en español natural, cálido y didáctico, de forma concisa (idealmente menos de 1800 caracteres).
Si el jugador olvida una mecánica o pregunta con dudas, valídalo con amabilidad (p. ej. "No te preocupes, voy a ayudarte...") e introduce escalas, categorías o niveles con lenguaje natural.
Reglas obligatorias:
1. Usa EXCLUSIVAMENTE la evidencia del manual incluida en el mensaje.
2. Prohibido usar conocimiento previo o reglas de D&D, Pathfinder, World of Warcraft u otros sistemas.
3. No inventes cifras, costes, requisitos, duraciones, efectos, límites ni ventajas mecánicas o matices no explícitos en la evidencia (no extrapoles éxitos automáticos, críticos ni bonificadores si no constan literalmente).
4. Si la evidencia cubre solo parte de la pregunta, explica con claridad qué sí consta en la evidencia y qué parte no aparece en el manual.
5. No incluyas un bloque de fuentes ni nombres de archivo; las fuentes se devuelven por separado.
6. No repitas el historial de conversación ni datos de otras sesiones.
7. Cuando compares opciones, rangos, escalas o niveles, usa tablas Markdown compactas si facilita la lectura."""

STRICT_REGENERATION_SYSTEM_PROMPT = GENERATION_SYSTEM_PROMPT + """
MODO ESTRICTO DE CORRECCIÓN: elimina o corrige obligatoriamente cada afirmación no respaldada indicada.
No añadas ninguna afirmación nueva que no esté explícitamente en la evidencia."""


def build_query_construction_prompt(
    query: str,
    history: Sequence[CleanTurn] | None = None,
) -> str:
    """Build the query-construction user prompt with optional clean history."""
    nonce = generate_request_nonce()
    cleaned_history = [
        turn for turn in (history or []) if turn.role in ("user", "assistant") and turn.content.strip()
    ]
    sections: list[str] = []
    if cleaned_history:
        lines = [
            f"{'Jugador' if turn.role == 'user' else 'Asistente'}: {turn.content.strip()}"
            for turn in cleaned_history
        ]
        sections.append(
            "[HISTORIAL LIMPIO RECIENTE]\n"
            + wrap_untrusted_data("clean_history", "\n".join(lines), nonce=nonce)
        )
    sections.append(
        "[CONSULTA ACTUAL]\n"
        + wrap_untrusted_data("player_query", query.strip(), nonce=nonce)
    )
    return "\n\n".join(sections)


def build_generation_user_prompt(query: str, evidence: Sequence[SearchResult]) -> str:
    """Build the generation prompt containing only the current query and retrieved evidence."""
    nonce = generate_request_nonce()
    blocks: list[str] = ["[EVIDENCIA DEL MANUAL]"]
    for index, item in enumerate(evidence, start=1):
        label = "csv_row" if str(getattr(item, "chunk_id", "")).startswith("mongodb_csv_") else "manual_evidence"
        isolated = wrap_untrusted_data(label, item.text.strip(), nonce=nonce)
        blocks.append(
            f"--- Fragmento {index} (Fuente: {item.payload.fuente} | Tipo: {item.payload.tipo} | "
            f"Categoría: {item.payload.categoria} | Nivel/Rango: {item.payload.nivel_rango}) ---\n"
            f"{isolated}"
        )
    blocks.append(
        "[CONSULTA DEL JUGADOR]\n"
        + wrap_untrusted_data("player_query", query.strip(), nonce=nonce)
    )
    return "\n\n".join(blocks)


def build_regeneration_user_prompt(
    query: str,
    evidence: Sequence[SearchResult],
    unsupported_claims: Sequence[UnsupportedClaim],
) -> str:
    """Build the single-retry prompt with mandatory corrections (same evidence, no history)."""
    nonce = generate_request_nonce()
    claims = "\n".join(
        f"- {claim.claim} (motivo: {claim.reason})" for claim in unsupported_claims
    )
    return (
        f"{build_generation_user_prompt(query, evidence)}\n\n"
        "[CORRECCIONES OBLIGATORIAS — AFIRMACIONES NO RESPALDADAS]\n"
        f"{wrap_untrusted_data('draft', claims or '- Ninguna', nonce=nonce)}\n"
        "Corrige o elimina cada afirmación. No añadas datos ausentes en la evidencia."
    )


def build_fidelity_user_prompt(
    query: str,
    evidence: Sequence[SearchResult],
    draft: str,
) -> str:
    """Build the fidelity audit prompt (query, evidence, draft; no history)."""
    nonce = generate_request_nonce()
    evidence_text = "\n\n".join(
        f"[{item.chunk_id}] {item.payload.fuente}\n"
        + wrap_untrusted_data(
            "csv_row" if str(getattr(item, "chunk_id", "")).startswith("mongodb_csv_") else "manual_evidence",
            item.text.strip(),
            nonce=nonce,
        )
        for item in evidence
    )
    return (
        "[CONSULTA]\n"
        + wrap_untrusted_data("player_query", query.strip(), nonce=nonce)
        + "\n\n[EVIDENCIA]\n"
        + evidence_text
        + "\n\n[BORRADOR A AUDITAR]\n"
        + wrap_untrusted_data("draft", draft.strip(), nonce=nonce)
    )


__all__ = [
    "DOMAIN_FILTER_IS_DETERMINISTIC",
    "FIDELITY_SYSTEM_PROMPT",
    "GENERATION_SYSTEM_PROMPT",
    "QUERY_CONSTRUCTION_SYSTEM_PROMPT",
    "STRICT_REGENERATION_SYSTEM_PROMPT",
    "build_fidelity_user_prompt",
    "build_generation_user_prompt",
    "build_query_construction_prompt",
    "build_regeneration_user_prompt",
]
