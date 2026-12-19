"""Deterministic Markdown formatter for single-spell and multi-spell query results."""

from __future__ import annotations

import re
from typing import Sequence

from dmai_agent.rag.schemas import SearchResult

_MISSING = "No especificado en el manual"

_SPELL_LIST_HINT_RE = re.compile(
    r"\b(lista|listar|listado|cuales\s+son|todos\s+los|mejores|poderos\w*|compar\w*|filtr\w*)\b",
    re.IGNORECASE,
)

_SPELL_INTENT_RE = re.compile(
    r"\b(hechizo|hechizos|spell|spells|conjuro|conjuros|truco|trucos|sortilegio|sortilegios)\b",
    re.IGNORECASE,
)


def parse_csv_result_fields(doc: SearchResult) -> dict[str, str]:
    """Extract key: value pairs from a SearchResult produced by MongoCsvTool."""
    fields: dict[str, str] = {}
    parts = [p.strip() for p in (doc.text or "").split(" | ") if p.strip()]
    for part in parts:
        if ":" not in part:
            continue
        key, value = part.split(":", 1)
        k = key.strip()
        v = value.strip()
        if k and v:
            fields[k] = v
    if "Nombre" not in fields and parts and ":" not in parts[0]:
        fields["Nombre"] = parts[0]
    return fields


def _bool_es(raw: str | None) -> str:
    if raw is None or not raw.strip():
        return _MISSING
    low = raw.strip().lower()
    if low in {"true", "sí", "si", "1", "yes"}:
        return "Sí"
    if low in {"false", "no", "0"}:
        return "No"
    return raw.strip()


def _duration_es(raw: str | None) -> str:
    if raw is None or not raw.strip():
        return _MISSING
    val = raw.strip()
    if val == "0":
        return "Instantáneo (0 turnos)"
    if val.isdigit():
        n = int(val)
        return f"{n} turno" if n == 1 else f"{n} turnos"
    return val


def _cooldown_es(raw: str | None) -> str:
    if raw is None or not raw.strip():
        return _MISSING
    val = raw.strip()
    if val.isdigit():
        n = int(val)
        return f"{n} turno" if n == 1 else f"{n} turnos"
    return val


def _detect_cost(fields: dict[str, str]) -> tuple[str, str]:
    for label in ("Maná", "Espíritu", "Cordura", "Chi", "Coste"):
        if label in fields and fields[label].strip():
            return label, fields[label].strip()
    return "Maná / Espíritu / Cordura", _MISSING


def format_single_spell(doc: SearchResult) -> str:
    """Format a single spell SearchResult into the exact deterministic Markdown template."""
    fields = parse_csv_result_fields(doc)
    nombre = fields.get("Nombre") or fields.get("Hechizo") or _MISSING
    tipo = fields.get("Tipo") or _MISSING
    categoria = fields.get("Tipo de hechizo") or fields.get("Categoría") or _MISSING
    utilidad = fields.get("Utilidad") or _MISSING
    ranuras = fields.get("Ranuras de hechizo") or fields.get("Ranuras") or _MISSING
    cost_label, cost_value = _detect_cost(fields)
    acciones = fields.get("Acciones") or _MISSING
    aoo = _bool_es(fields.get("Ataque Oportunidad") or fields.get("Ataque de Oportunidad"))
    canalizable = _bool_es(fields.get("Canalizable"))
    duracion = _duration_es(fields.get("Turnos") or fields.get("Duración"))
    enfriamiento = _cooldown_es(fields.get("Enfriamiento"))
    efecto = fields.get("Efecto") or fields.get("Efecto Principal") or _MISSING
    descripcion = fields.get("Descripción") or fields.get("Descripcion") or _MISSING

    return (
        f"### {nombre}\n\n"
        f"> **Tipo:** {tipo} · **Categoría:** {categoria} · **Utilidad:** {utilidad}\n\n"
        f"| Ranuras | Coste ({cost_label}) | Acciones | Ataque de Oportunidad | Canalizable | Duración | Enfriamiento |\n"
        f"| :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n"
        f"| {ranuras} | {cost_value} | {acciones} | {aoo} | {canalizable} | {duracion} | {enfriamiento} |\n\n"
        f"**Efecto Principal:**\n"
        f"`{efecto}`\n\n"
        f"**Descripción y Reglas:**\n"
        f"{descripcion}"
    )


def format_spell_list(docs: Sequence[SearchResult]) -> str:
    """Format multiple spells into a deterministic summary table with an offer for details."""
    lines = [
        "Aquí tienes los hechizos encontrados en el manual según tu consulta:\n",
        "| Hechizo | Tipo | Categoría | Coste | Utilidad |",
        "| --- | --- | --- | --- | --- |",
    ]
    for doc in docs:
        fields = parse_csv_result_fields(doc)
        nombre = fields.get("Nombre") or fields.get("Hechizo") or _MISSING
        tipo = fields.get("Tipo") or _MISSING
        categoria = fields.get("Tipo de hechizo") or fields.get("Categoría") or _MISSING
        cost_label, cost_value = _detect_cost(fields)
        coste = f"{cost_value} ({cost_label})" if cost_value != _MISSING else _MISSING
        utilidad = fields.get("Utilidad") or _MISSING
        lines.append(f"| {nombre} | {tipo} | {categoria} | {coste} | {utilidad} |")

    lines.append(
        "\nSi quieres ver la ficha completa con reglas, duración y enfriamiento de alguno en concreto, dime su nombre y te la muestro."
    )
    return "\n".join(lines)


def is_spell_list_query(query: str) -> bool:
    """Return True if the query appears to ask for a list/comparison of spells."""
    return bool(_SPELL_LIST_HINT_RE.search(query or ""))


def has_spell_intent(query: str) -> bool:
    """Return True if the query explicitly asks about spells or spell categories."""
    return bool(_SPELL_INTENT_RE.search(query or ""))


def is_structured_csv_spell(doc: SearchResult) -> bool:
    """Return True only if doc is a structured spell row from MongoCsvTool (not a Qdrant chunk)."""
    if getattr(doc.payload, "tipo", None) != "hechizo":
        return False
    text = doc.text or ""
    if "|" not in text or ":" not in text:
        return False
    chunk_id = str(getattr(doc, "chunk_id", "") or "")
    return chunk_id.startswith("mongodb_csv_")


def try_format_spell_response(query: str, docs: Sequence[SearchResult]) -> str | None:
    """Return deterministic Markdown if docs represent structured CSV spells; otherwise None."""
    if not docs:
        return None
    spell_docs = [d for d in docs if is_structured_csv_spell(d)]
    if not spell_docs:
        return None
    all_are_csv_spells = len(spell_docs) == len(docs)
    list_hint = is_spell_list_query(query)
    spell_intent = has_spell_intent(query)
    if not all_are_csv_spells and not spell_intent:
        return None
    if len(spell_docs) == 1 and not list_hint:
        return format_single_spell(spell_docs[0])
    if len(spell_docs) > 1 or list_hint:
        return format_spell_list(spell_docs)
    return None


__all__ = [
    "format_single_spell",
    "format_spell_list",
    "has_spell_intent",
    "is_spell_list_query",
    "is_structured_csv_spell",
    "parse_csv_result_fields",
    "try_format_spell_response",
]
