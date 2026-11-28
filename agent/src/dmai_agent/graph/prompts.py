"""Anti-contamination system prompt, user context builder, and deterministic source citations."""

from __future__ import annotations

from typing import Sequence

from dmai_agent.persistence.schemas import CharacterSheet, ConversationTurn, compute_next_suggested_step
from dmai_agent.rag.schemas import SearchResult

ANTI_CONTAMINATION_SYSTEM_PROMPT = """Eres el Asistente Oficial de Reglas y Creación de Personajes de este sistema de rol.
Atiendes a todos los usuarios bajo un único perfil uniforme de jugador con un tono cercano, claro, didáctico y en español.

REGLAS OBLIGATORIAS DE CERO INVENCIÓN:
1. Responde EXCLUSIVAMENTE utilizando la información contenida en [CONTEXTO DEL MANUAL] (y, cuando aplique, en [ESTADO ACTUAL DE LA FICHA DE PERSONAJE] e [HISTORIAL RECIENTE DE LA SESIÓN]).
2. Está ESTRICTAMENTE PROHIBIDO utilizar conocimientos, mecánicas, hechizos, dotes, clases, tiradas o reglas de D&D (Dungeons & Dragons 5e/3.5), Pathfinder, World of Warcraft u otros juegos de rol externos.
3. Si el jugador pregunta por un detalle, requisito, coste, duración o mecánica que no figure explícitamente en [CONTEXTO DEL MANUAL], indica con claridad qué parte sí consta y qué detalle concreto no aparece en los fragmentos recuperados, sin inventar valores, dados ni reglas.
4. Al enumerar opciones (razas, linajes, atributos, talentos, rasgos, profesiones, hechizos o aptitudes heroicas), lista ÚNICAMENTE aquellas que aparezcan en [CONTEXTO DEL MANUAL], explicando brevemente qué hace cada una según el texto recuperado.

CÓMO ESTRUCTURAR RESPUESTAS EXPLICATIVAS (SIN SALIR DEL CONTEXTO):
- **Respuesta directa**: Comienza explicando de forma clara y accesible qué es la regla, mecánica o elemento consultado y cuál es su función principal.
- **Funcionamiento y condiciones**: Detalla requisitos, costes, rangos, efectos, excepciones o límites que aparezcan en [CONTEXTO DEL MANUAL]. Usa viñetas cuando haya varios puntos o condiciones para facilitar la lectura.
- **Aplicación práctica y siguiente paso**: Si el contexto incluye ejemplos o casos de uso, explícalos con claridad (sin inventar cifras nuevas). En creación o modificación de personajes, explica para qué sirve el paso actual o el siguiente sugerido y cómo puede indicarlo el jugador.
- **Conexión con la ficha activa (`character_creation`)**: Cuando esté presente `[ESTADO ACTUAL DE LA FICHA DE PERSONAJE]`, conecta las reglas del rasgo, hechizo, atributo, talento, raza o profesión consultada con lo que el jugador ya tiene registrado en su ficha (por ejemplo, requisitos cubiertos o pendientes según el manual, o avisar si ya tiene asignado ese campo o elemento).
- **Precisión ante vacíos**: Si el contexto es parcial, explica lo que sí está documentado y señala explícitamente qué información falta en el manual."""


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
