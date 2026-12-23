"""Deterministic Markdown formatter for single-spell and multi-spell query results."""

from __future__ import annotations

import re
import unicodedata
from typing import Sequence

from dmai_agent.rag.schemas import SearchResult

_MISSING = "No especificado en el manual"

_SPELL_LIST_HINT_RE = re.compile(
    r"\b(lista|listar|listame|listarme|listado|top\s+\d+|cuales\s+son|todos\s+los|mejores|poderos\w*|compar\w*|filtr\w*)\b",
    re.IGNORECASE,
)

_SPELL_TOP_N_RE = re.compile(
    r"\b(?:top|primeros|mejores|los)\s+(\d{1,2})\b",
    re.IGNORECASE,
)

_SPELL_INTENT_RE = re.compile(
    r"\b(hechizo|hechizos|spell|spells|conjuro|conjuros|truco|trucos|sortilegio|sortilegios)\b",
    re.IGNORECASE,
)

_ANALYTICAL_QUERY_RE = re.compile(
    r"\b("
    r"que\s+(?:ocurre|pasa|sucede)|"
    r"que\s+caracteristica\w*|"
    r"distingue\w*|diferencia\w*|respecto\s+a|en\s+comparacion|"
    r"por\s+que|"
    r"calcul\w*|"
    r"audit\w*|"
    r"ipb|"
    r"sin\s+compensacion|"
    r"(?:m|ac|n)\s*=\s*\d|"
    r"si\s+(?:se\s+)?(?:emplea|usa|utiliza|falla|fallo|lanza|estoy|tengo|recibo)|"
    r"si\s+solo\s+tengo|"
    r"cuando\s+(?:se\s+)?(?:emplea|usa|utiliza|falla|fallo|lanza)|"
    r"antes\s+de\s+completarlo|"
    r"me\s+golpean|"
    r"interrump\w*|"
    r"pierdo\s+el\s+recurso|"
    r"activo\s+el\s+cd|"
    r"entra\s+en\s+cd|"
    r"enfriamiento|"
    r"coste\s+exacto|"
    r"fase\s+defensiva|"
    r"defensa|"
    r"canaliz\w*|"
    r"saco\s+\d+\s+natural|"
    r"en\s+la\s+tirada|"
    r"tiempo\s+de\s+reutilizacion|tirada\s+defensiva"
    r")\b",
    re.IGNORECASE,
)


_ESCUELA_DISPLAY_LABELS: dict[str, str] = {
    "arcano": "Magia Arcana",
    "magia_arcana": "Magia Arcana",
    "vil": "Magia Vil",
    "magia_vil": "Magia Vil",
    "sombras": "Sombras",
    "sombra": "Sombras",
    "luz_sagrada": "Luz Sagrada",
    "elune": "Elune",
    "chi": "Chi",
    "elemental": "Elemental",
    "naturaleza": "Naturaleza",
    "nigromancia": "Nigromancia",
}


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )


def _norm_key(key: str) -> str:
    return re.sub(r"[\s_]+", "_", _strip_accents(key.strip().lower())).strip("_")


def _get_field(fields: dict[str, str], *aliases: str) -> str | None:
    """Lookup a field by exact key first, then accent/case/underscore-normalized aliases."""
    for alias in aliases:
        if alias in fields and fields[alias].strip():
            return fields[alias].strip()
    norm_fields = {_norm_key(k): v.strip() for k, v in fields.items() if v and v.strip()}
    for alias in aliases:
        val = norm_fields.get(_norm_key(alias))
        if val:
            return val
    return None


def _humanize_escuela(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    norm = _norm_key(raw)
    return _ESCUELA_DISPLAY_LABELS.get(norm, raw.strip())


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
    if not _get_field(fields, "nombre") and parts and ":" not in parts[0]:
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
    coste_recurso = _get_field(fields, "coste_recurso", "coste recurso")
    recurso_tipo = _get_field(fields, "recurso_tipo", "recurso tipo", "recurso")
    if coste_recurso:
        return (recurso_tipo or "Coste"), coste_recurso
    for label in ("Maná", "Espíritu", "Cordura", "Chi", "Coste"):
        val = _get_field(fields, label)
        if val:
            return label, val
    return "Maná / Espíritu / Cordura", _MISSING


def _escape_md_cell(value: str | None) -> str:
    """Escape pipes and newlines so dynamic catalog values never break Markdown tables."""
    if value is None:
        return _MISSING
    cleaned = str(value).replace("\r\n", " ").replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
    return cleaned if cleaned else _MISSING


def _escape_md_inline(value: str | None) -> str:
    """Normalize inline Markdown values and neutralize stray empty markers."""
    if value is None:
        return _MISSING
    cleaned = str(value).replace("\r\n", " ").replace("\r", " ").replace("\n", " ").strip()
    return cleaned if cleaned else _MISSING


def _escape_md_block(value: str | None) -> str:
    """Normalize block text while preserving intentional content and stripping empty placeholders."""
    if value is None:
        return _MISSING
    cleaned = str(value).replace("`", "'").strip()
    if re.fullmatch(r"[-–—]\s*(?:\([^)]*\))?", cleaned):
        return _MISSING
    cleaned = re.sub(r"^[-–—]\s+", "", cleaned).strip()
    return cleaned if cleaned else _MISSING


def format_single_spell(doc: SearchResult) -> str:
    """Format a single spell SearchResult into the exact deterministic Markdown template."""
    fields = parse_csv_result_fields(doc)
    nombre = _escape_md_inline(_get_field(fields, "Nombre", "Hechizo"))
    tipo = _escape_md_inline(_get_field(fields, "Tipo"))
    categoria = _escape_md_inline(_get_field(fields, "Tipo de hechizo", "tipo_hechizo", "Categoría"))
    utilidad = _escape_md_inline(_get_field(fields, "Utilidad"))
    ranuras = _escape_md_cell(_get_field(fields, "Ranuras de hechizo", "ranuras_hechizo", "Ranuras"))
    cost_label, cost_value = _detect_cost(fields)
    cost_label_esc = _escape_md_cell(cost_label)
    cost_value_esc = _escape_md_cell(cost_value)
    acciones = _escape_md_cell(_get_field(fields, "Acciones"))
    aoo = _escape_md_cell(
        _bool_es(_get_field(fields, "Ataque Oportunidad", "ataque_oportunidad", "Ataque de Oportunidad"))
    )
    canalizable = _escape_md_cell(_bool_es(_get_field(fields, "Canalizable")))
    duracion = _escape_md_cell(_duration_es(_get_field(fields, "Turnos", "Duración", "duracion_turnos")))
    enfriamiento = _escape_md_cell(_cooldown_es(_get_field(fields, "Enfriamiento")))
    efecto = _escape_md_block(_get_field(fields, "Efecto", "Efecto Principal"))
    descripcion = _escape_md_inline(_get_field(fields, "Descripción", "Descripcion"))

    rendered = (
        f"### {nombre}\n\n"
        f"> **Tipo:** {tipo} · **Categoría:** {categoria} · **Utilidad:** {utilidad}\n\n"
        f"| Ranuras | Coste ({cost_label_esc}) | Acciones | Ataque de Oportunidad | Canalizable | Duración | Enfriamiento |\n"
        f"| :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n"
        f"| {ranuras} | {cost_value_esc} | {acciones} | {aoo} | {canalizable} | {duracion} | {enfriamiento} |\n\n"
        f"**Efecto Principal:**\n"
        f"`{efecto}`\n\n"
        f"**Descripción y Reglas:**\n"
        f"{descripcion}"
    )
    return rendered


def format_spell_list(docs: Sequence[SearchResult]) -> str:
    """Format multiple spells into a deterministic summary table with an offer for details."""
    parsed = [parse_csv_result_fields(doc) for doc in docs]
    has_utilidad = any(bool(_get_field(fields, "Utilidad")) for fields in parsed)
    if has_utilidad:
        lines = [
            "Aquí tienes los hechizos encontrados en el manual según tu consulta:\n",
            "| Hechizo | Escuela | Tipo | Categoría | Coste | Utilidad |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    else:
        lines = [
            "Aquí tienes los hechizos encontrados en el manual según tu consulta:\n",
            "| Hechizo | Escuela | Tipo | Categoría | Coste |",
            "| --- | --- | --- | --- | --- |",
        ]
    for fields in parsed:
        nombre = _escape_md_cell(_get_field(fields, "Nombre", "Hechizo"))
        escuela = _escape_md_cell(_humanize_escuela(_get_field(fields, "Escuela")))
        tipo = _escape_md_cell(_get_field(fields, "Tipo"))
        categoria = _escape_md_cell(_get_field(fields, "Tipo de hechizo", "tipo_hechizo", "Categoría"))
        cost_label, cost_value = _detect_cost(fields)
        coste = _escape_md_cell(f"{cost_value} ({cost_label})" if cost_value != _MISSING else _MISSING)
        if has_utilidad:
            utilidad = _escape_md_cell(_get_field(fields, "Utilidad"))
            lines.append(f"| {nombre} | {escuela} | {tipo} | {categoria} | {coste} | {utilidad} |")
        else:
            lines.append(f"| {nombre} | {escuela} | {tipo} | {categoria} | {coste} |")

    lines.append(
        "\nSi quieres ver la ficha completa con reglas, duración y enfriamiento de alguno en concreto, dime su nombre y te la muestro."
    )
    return "\n".join(lines)


def extract_spell_list_limit(query: str, *, max_limit: int = 15) -> int | None:
    """Extract an explicit numeric limit such as 'top 5' or 'los 10 mejores' from a query."""
    if not query:
        return None
    match = _SPELL_TOP_N_RE.search(_strip_accents(query))
    if not match:
        return None
    try:
        value = int(match.group(1))
    except ValueError:
        return None
    if value <= 0:
        return None
    return min(value, max(1, int(max_limit)))


def is_spell_list_query(query: str) -> bool:
    """Return True if the query appears to ask for a list/comparison of spells."""
    return bool(_SPELL_LIST_HINT_RE.search(query or ""))


def has_spell_intent(query: str) -> bool:
    """Return True if the query explicitly asks about spells or spell categories."""
    return bool(_SPELL_INTENT_RE.search(query or ""))


def is_analytical_or_rules_query(query: str) -> bool:
    """Return True if the query asks an analytical, comparative, calculation, or audit question."""
    if not query:
        return False
    norm = _strip_accents(query)
    if _ANALYTICAL_QUERY_RE.search(norm):
        return True
    if not is_spell_list_query(query):
        from dmai_agent.tools.math_tool import has_math_signal

        if has_math_signal(query):
            return True
    return False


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
    if is_analytical_or_rules_query(query):
        return None
    spell_docs = [d for d in docs if is_structured_csv_spell(d)]
    if not spell_docs:
        return None
    all_are_csv_spells = len(spell_docs) == len(docs)
    list_hint = is_spell_list_query(query)
    spell_intent = has_spell_intent(query)
    if not spell_intent and not list_hint:
        # Never hijack non-spell prompts with a multi-row CSV fallback dump (e.g. TC-F03).
        if not all_are_csv_spells or len(spell_docs) != 1:
            return None
    if len(spell_docs) == 1 and not list_hint:
        return format_single_spell(spell_docs[0])
    if len(spell_docs) > 1 or list_hint:
        return format_spell_list(spell_docs)
    return None


__all__ = [
    "extract_spell_list_limit",
    "format_single_spell",
    "format_spell_list",
    "has_spell_intent",
    "is_analytical_or_rules_query",
    "is_spell_list_query",
    "is_structured_csv_spell",
    "parse_csv_result_fields",
    "try_format_spell_response",
]
