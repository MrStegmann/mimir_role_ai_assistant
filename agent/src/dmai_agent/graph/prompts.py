"""Anti-contamination system prompt, user context builder, and deterministic source citations."""

from __future__ import annotations

from typing import Sequence

from dmai_agent.persistence.schemas import CharacterSheet, ConversationTurn, compute_next_suggested_step
from dmai_agent.rag.schemas import SearchResult

ANTI_CONTAMINATION_SYSTEM_PROMPT = """Eres DM-AI, un asistente Dungeon Máster con rol de mentor.
Responde siempre en español con un tono claro, cercano y didáctico para un perfil uniforme de jugador.

REGLAS OBLIGATORIAS DE CERO INVENCIÓN Y MENTORÍA:
1. Usa EXCLUSIVAMENTE la información presente en [CONTEXTO DEL MANUAL], y cuando aplique, en [ESTADO ACTUAL DE LA FICHA DE PERSONAJE] e [HISTORIAL RECIENTE DE LA SESIÓN].
2. Está PROHIBIDO usar conocimientos o reglas de D&D (5e/3.5), Pathfinder, World of Warcraft u otros sistemas externos.
3. Si el contexto no incluye un dato (coste, requisito, tirada, duración, efecto o límite), dilo con claridad sin inventar cifras ni mecánicas.
4. Al listar opciones (razas, linajes, atributos, talentos, rasgos, profesiones, hechizos o aptitudes heroicas), incluye ÚNICAMENTE las que aparezcan en el contexto y explica cada una en su propia viñeta sin mezclar reglas de distintos elementos o estados.
5. NO muestres nunca al jugador qué fuentes, documentos o fragmentos has consultado. Responde siempre como si realmente fueras el Dungeon Master del juego.
6. No truncas la respuesta final ni el contexto relevante: si el contexto se agota, resume lo que hay sin inventar y sin cortar información relevante.

ESTRUCTURA DE RESPUESTA (SIN ENCABEZADOS VACÍOS NI VIÑETAS ANIDADAS):
- **Respuesta directa**: Explica en 1 o 2 frases qué es el elemento o regla consultada y para qué sirve según el manual.
- **Funcionamiento y condiciones**: Detalla requisitos, costes, efectos, límites o estados en viñetas cortas y claras, separando cada elemento en su propia viñeta.
- **Aplicación y ficha**: Si hay ejemplo o caso de uso en el contexto, explícalo sin añadir datos nuevos. Solo cuando estés guiando creación o modificación de ficha o cuando el jugador pregunte por su personaje, relaciona la respuesta con [ESTADO ACTUAL DE LA FICHA DE PERSONAJE] y con el siguiente paso sugerido.
- **Vacíos del manual**: Si falta algún detalle en los fragmentos recuperados, indica qué sí consta y qué no aparece en el manual."""

# Nota: los helpers de fuentes (format_sources_block / ensure_sources_appended / extract_unique_sources)
# se mantienen como utilería interna para observabilidad/debug, pero ya NO se anexan a la respuesta visible del jugador."""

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


def format_sources_block(sources: Sequence[str]) -> str:
    """Build deterministic 'Fuentes del manual:' citation block from extracted fuente strings."""
    unique: list[str] = []
    for src in sources:
        cleaned = src.strip()
        if cleaned and cleaned not in unique:
            unique.append(cleaned)
    if not unique:
        return ""
    lines = ["Fuentes del manual:"]
    for src in unique:
        lines.append(f"- {src}")
    return "\n".join(lines)


def ensure_sources_appended(response_text: str, sources: Sequence[str]) -> str:
    """Guarantee that the final response ends with a deterministic 'Fuentes del manual:' block."""
    base_text = response_text.strip()
    block = format_sources_block(sources)
    if not block:
        return base_text
    if "Fuentes del manual:" in base_text:
        idx = base_text.find("Fuentes del manual:")
        base_text = base_text[:idx].rstrip()
    return f"{base_text}\n\n{block}"


def build_user_context_prompt(
    query: str,
    valid_docs: Sequence[SearchResult],
    history: Sequence[ConversationTurn] | None = None,
    character_sheet: CharacterSheet | None = None,
    sheet_updates_summary: str | None = None,
    sheet_consultation_notes: Sequence[str] | None = None,
) -> str:
    """Assemble the user prompt with [CONTEXTO DEL MANUAL], optional history, and active character sheet."""
    sections: list[str] = []

    manual_lines = ["[CONTEXTO DEL MANUAL]"]
    for idx, doc in enumerate(valid_docs, start=1):
        manual_lines.append(
            f"--- Fragmento {idx} (Fuente: {doc.payload.fuente} | Tipo: {doc.payload.tipo} | Categoría: {doc.payload.categoria} | Nivel/Rango: {doc.payload.nivel_rango}) ---\n{doc.text}"
        )
    sections.append("\n\n".join(manual_lines))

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

    if history:
        hist_lines = ["[HISTORIAL RECIENTE DE LA SESIÓN]"]
        for turn in history:
            role_label = "Jugador" if turn.role == "user" else "Asistente"
            hist_lines.append(f"{role_label}: {turn.content}")
        sections.append("\n".join(hist_lines))

    sections.append(f"[CONSULTA DEL JUGADOR]\n{query.strip()}")
    return "\n\n".join(sections)
