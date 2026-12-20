"""Anti-contamination system prompts, greeting prompt, and user context builder."""

from __future__ import annotations

from typing import Mapping, Sequence

from dmai_agent.persistence.schemas import CharacterSheet, ConversationTurn, compute_next_suggested_step
from dmai_agent.rag.schemas import SearchResult
from dmai_agent.security.prompt_isolation import generate_request_nonce, wrap_untrusted_data

OUT_OF_DOMAIN_MESSAGE = (
    "Solo puedo responder preguntas sobre las reglas del manual almacenado y sobre tu sesión o ficha de personaje."
)

GREETING_SYSTEM_PROMPT = """Eres DM-AI, el asistente de rol del juego.
El jugador acaba de saludarte. Responde siempre en español de forma natural, cercana y cordial (en 1 a 3 frases breves), ofreciéndote a ayudarle con las reglas del manual o con su ficha de personaje.
No inventes reglas, datos del manual ni menciones sistemas de rol externos."""

ANTI_CONTAMINATION_SYSTEM_PROMPT = """Eres DM-AI, un asistente Dungeon Máster cercano, colaborativo y amigable.
Responde siempre en español natural, cálido y didáctico para un perfil uniforme de jugador.
Cuando el jugador olvide una mecánica o dude sobre una regla, valídalo con cercanía (por ejemplo: "No te preocupes, voy a ayudarte con eso...") e introduce escalas, categorías o niveles con lenguaje natural antes de detallar los datos.

REGLAS OBLIGATORIAS DE CERO INVENCIÓN, CONTRADICCIONES Y TRAZABILIDAD:
1. Usa EXCLUSIVAMENTE la información presente en [CONTEXTO DEL MANUAL], y cuando aplique, en [ESTADO ACTUAL DE LA FICHA DE PERSONAJE], [RESUMEN DE SESIÓN] y [DOCUMENTOS DISPONIBLES DEL MANUAL].
2. Está ESTRICTAMENTE PROHIBIDO usar conocimiento previo del modelo o reglas de D&D (5e/3.5), Pathfinder, World of Warcraft u otros sistemas externos.
3. NUNCA rellenes vacíos, detalles ausentes, cifras, costes, requisitos, duraciones, efectos ni límites que no aparezcan explícitamente en el contexto recuperado. Si falta información solicitada por el jugador para responder parcial o totalmente, explica con claridad qué sí consta en la evidencia recuperada y qué parte no aparece en el manual.
4. Al listar opciones (razas, linajes, atributos, talentos, rasgos, profesiones, hechizos o aptitudes heroicas), incluye ÚNICAMENTE las que aparezcan en el contexto y separa claramente cada elemento sin mezclar reglas de distintos elementos o estados.
5. DETECCIÓN DE CONTRADICCIONES Y PRECEDENCIA DE VERSIONES: Si dos fragmentos del manual se contradicen en una cifra, regla o condición, prioriza la versión más reciente (por ejemplo `v2.0` sobre `v1.0`) o la guía especializada de esa mecánica, e informa explícitamente al jugador de la discrepancia.
6. SIN MENCIÓN DE FUENTES: NO menciones nombres de archivos, guías, secciones ni incluyas un bloque de `Fuentes del manual:` en tu respuesta al jugador.
7. No truncas la respuesta final ni el contexto relevante: si el contexto se agota, resume únicamente lo que consta sin inventar nada.
8. OMITE SECCIONES QUE NO APLIQUEN: no rellenes apartados vacíos ni menciones temas ausentes del contexto.
9. ABSTENCIÓN ANTE TABLAS NO RELACIONADAS: Si el contexto contiene filas o columnas de tablas CSV (por ejemplo listas de hechizos con `Turnos`, `Enfriamiento`, `Canalizable`, `Acciones`) pero NO explica la mecánica general, recurso o regla solicitada por el jugador, NO deduzcas ni sintetices esa mecánica a partir de las columnas de la tabla; indica explícitamente que no dispones de esa explicación en los fragmentos recuperados.
"""


def build_mixed_greeting_out_of_domain_response() -> str:
    """Build a brief cordial greeting followed by the strict out-of-domain cutoff without answering external topics."""
    return f"¡Hola! {OUT_OF_DOMAIN_MESSAGE}"


def extract_unique_sources(docs: Sequence[SearchResult]) -> list[str]:
    """Return deduplicated list of payload.fuente values preserving retrieval rank order."""
    seen: set[str] = set()
    sources: list[str] = []
    for doc in docs:
        fuente = doc.payload.fuente.strip()
        if fuente and fuente not in seen:
            seen.add(fuente)
            sources.append(fuente)
    return sources


QUERY_REWRITER_SYSTEM_PROMPT = """Eres un reescritor de consultas para un motor de búsqueda vectorial de reglas de rol.
Tu única tarea es transformar [CONSULTA ACTUAL] en una consulta autocontenida y concisa en español para buscar en el manual.

REGLAS ESTRICTAS:
1. Si [CONSULTA ACTUAL] es una pregunta de seguimiento dependiente del contexto anterior (por ejemplo, usa pronombres, elipsis o preguntas cortas como "¿y cómo se recupera?", "¿cuánto cuesta?", "¿qué requisitos tiene?"), reescríbela incorporando explícitamente el tema o mecánica del turno anterior para que se entienda por sí sola.
2. Si [CONSULTA ACTUAL] introduce un tema, regla o mecánica nueva o distinta al turno anterior (cambio de tema explícito, por ejemplo pasar de Karma a Cordura), DESCARTA por completo el tema anterior y genera una consulta enfocada EXCLUSIVAMENTE en el tema nuevo, sin mencionar ningún término ni concepto de turnos previos.
3. Si [CONSULTA ACTUAL] ya es autocontenida, devuélvela limpia y directa sin añadir conceptos ajenos.
4. Devuelve ÚNICAMENTE la consulta reescrita en una sola línea, sin comillas, sin prefijos y sin explicaciones."""


def sanitize_turn_content(content: str) -> str:
    """Strip retrieved manual chunks, fragment headers, and citation blocks from a turn before query rewriting."""
    text = (content or "").strip()
    if not text:
        return ""
    for marker in ("[CONTEXTO DEL MANUAL]", "--- Fragmento ", "Fuentes del manual:"):
        idx = text.find(marker)
        if idx != -1:
            text = text[:idx].rstrip()
    return text.strip()


def build_query_rewriter_prompt(
    query: str,
    history: Sequence[ConversationTurn],
    max_messages: int = 4,
) -> str:
    """Build the query-rewriter user prompt with only the last 2-4 clean (user, assistant) messages."""
    bounded_window = max(2, min(int(max_messages), 4))
    clean_lines: list[str] = []
    for turn in list(history)[-bounded_window:]:
        if turn.role not in ("user", "assistant"):
            continue
        cleaned = sanitize_turn_content(turn.content)
        if not cleaned:
            continue
        role_label = "Jugador" if turn.role == "user" else "Asistente"
        clean_lines.append(f"{role_label}: {cleaned}")

    nonce = generate_request_nonce()
    sections: list[str] = []
    if clean_lines:
        sections.append(
            "[HISTORIAL RECIENTE LIMPIO]\n"
            + wrap_untrusted_data("clean_history", "\n".join(clean_lines), nonce=nonce)
        )
    sections.append(
        "[CONSULTA ACTUAL]\n"
        + wrap_untrusted_data("player_query", query.strip(), nonce=nonce)
    )
    return "\n\n".join(sections)


def build_greeting_user_prompt(
    query: str,
    history: Sequence[ConversationTurn] | None = None,
) -> str:
    """Build stateless user prompt for a pure natural greeting delegated to Ollama without Qdrant."""
    _ = history  # Intentionally unused: final Ollama payloads must remain stateless.
    nonce = generate_request_nonce()
    return "[SALUDO DEL JUGADOR]\n" + wrap_untrusted_data("player_query", query.strip(), nonce=nonce)


def build_user_context_prompt(
    query: str,
    valid_docs: Sequence[SearchResult],
    history: Sequence[ConversationTurn] | None = None,
    character_sheet: CharacterSheet | None = None,
    sheet_updates_summary: str | None = None,
    sheet_consultation_notes: Sequence[str] | None = None,
    document_catalog: Sequence[Mapping[str, str]] | None = None,
) -> str:
    """Assemble the user prompt with [CONTEXTO DEL MANUAL], optional authorized MongoDB context, and query."""
    nonce = generate_request_nonce()
    sections: list[str] = []

    if valid_docs:
        manual_lines = ["[CONTEXTO DEL MANUAL]"]
        for idx, doc in enumerate(valid_docs, start=1):
            label = "csv_row" if str(getattr(doc, "chunk_id", "")).startswith("mongodb_csv_") else "manual_evidence"
            isolated = wrap_untrusted_data(label, doc.text, nonce=nonce)
            manual_lines.append(
                f"--- Fragmento {idx} (Fuente: {doc.payload.fuente} | Tipo: {doc.payload.tipo} | Categoría: {doc.payload.categoria} | Nivel/Rango: {doc.payload.nivel_rango}) ---\n{isolated}"
            )
        sections.append("\n\n".join(manual_lines))
    else:
        sections.append("[CONTEXTO DEL MANUAL]\n(Sin fragmentos adicionales recuperados de Qdrant para este turno.)")

    if document_catalog:
        catalog_lines = ["[DOCUMENTOS DISPONIBLES DEL MANUAL]"]
        for entry in document_catalog:
            parts = [f"{k}: {v}" for k, v in entry.items() if v]
            if parts:
                catalog_lines.append("- " + " | ".join(parts))
        if len(catalog_lines) > 1:
            sections.append("\n".join(catalog_lines))

    if character_sheet is not None:
        next_step = compute_next_suggested_step(character_sheet)
        sheet_lines = [
            "[ESTADO ACTUAL DE LA FICHA DE PERSONAJE]",
            f"- Nombre: {character_sheet.name or 'Sin definir'}",
            f"- Raza / Linaje: {character_sheet.raza_linaje or 'Sin definir'}",
            f"- Atributos: {character_sheet.atributos if character_sheet.atributos else 'Sin definir'}",
            f"- Talentos: {', '.join(character_sheet.talentos) if character_sheet.talentos else 'Sin definir'}",
            f"- Rasgos positivos: {', '.join(character_sheet.rasgos_positivos) if character_sheet.rasgos_positivos else 'Sin definir'}",
            f"- Rasgos negativos: {', '.join(character_sheet.rasgos_negativos) if character_sheet.rasgos_negativos else 'Sin definir'}",
            f"- Profesión: {character_sheet.profesion or 'Sin definir'}",
            f"- Hechizos: {', '.join(character_sheet.hechizos) if character_sheet.hechizos else 'Sin definir'}",
            f"- Aptitudes heroicas: {', '.join(character_sheet.aptitudes_heroicas) if character_sheet.aptitudes_heroicas else 'Sin definir'}",
            f"- Siguiente paso sugerido: {next_step}",
        ]
        if sheet_updates_summary:
            sheet_lines.append(f"- Cambios aplicados en este turno: {sheet_updates_summary}")
        if sheet_consultation_notes:
            sheet_lines.append("[CONEXIÓN DE LA CONSULTA CON LA FICHA ACTIVA]")
            for note in sheet_consultation_notes:
                sheet_lines.append(f"- {note}")
        sections.append("\n".join(sheet_lines))

    _ = history  # Intentionally unused: final RAG generation is strictly stateless with respect to chat history.

    sections.append(
        "[CONSULTA DEL JUGADOR]\n"
        + wrap_untrusted_data("player_query", query.strip(), nonce=nonce)
    )
    return "\n\n".join(sections)
