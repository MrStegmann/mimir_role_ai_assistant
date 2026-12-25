"""LLM tool for querying structured CSV collections stored in MongoDB without Qdrant."""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from typing import Any, Literal

from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from dmai_agent.concurrency.inference_gate import InferenceGate, timed_inference_slot
from dmai_agent.graph.spell_formatter import (
    extract_spell_list_limit,
    is_analytical_or_rules_query,
    is_spell_list_query,
)
from dmai_agent.llm.ollama_client import call_llm_generate, call_llm_generate_with_tools
from dmai_agent.observability.query_log import build_harness_event
from dmai_agent.persistence.csv_catalog_store import (
    SUPERSEDED_CATALOG_IDS,
    UNIFIED_SPELLS_COLLECTION,
    CsvCatalogStore,
    _strip_accents,
    pick_power_sort_columns,
)
from dmai_agent.rag.metadata import (
    build_validated_payload,
    format_fuente,
    infer_categoria,
    infer_nivel_rango,
    infer_tipo,
    infer_version,
)
from dmai_agent.rag.schemas import SearchResult, build_chunk_id

CSV_TOOL_PLANNER_SYSTEM_PROMPT = """Eres un asistente encargado de consultar datos exactos de las tablas CSV canónicas almacenadas en MongoDB (hechizos en la colección unificada `spells`, runas en `runes`, habilidades en `skills`, rasgos en `rasgos` y ejemplos heroicos en `heroics_examples` en estado `draft`).

REGLAS IMPORTANTES:
1. Si la pregunta pide CONTEOS TOTALES, DISTRIBUCIONES/DESGLOSES por columna (ej. "¿cuántos hechizos hay en total y por escuela?", "¿cuántos rasgos positivos/negativos existen?") o VALORES DISTINTOS de una columna en una colección CSV, DEBES llamar a `count_catalog_stats` (NO a `query_csv_collection`, porque esta tiene límite de filas).
2. Si la pregunta menciona un hechizo, runa, habilidad, rasgo o aptitud concreta, o pide LISTAR, FILTRAR o COMPARAR elementos de una tabla CSV (por ejemplo "los 10 hechizos arcanos más poderosos" o "top 5 hechizos de magia vil"), DEBES llamar a `query_csv_collection`.
3. Todos los hechizos registrados están en la colección unificada `spells` (con columna `escuela`). Usa EXCLUSIVAMENTE los nombres exactos de columnas canónicas y valores listados en el resumen de colecciones MongoDB que acompaña a la consulta; no inventes escuelas, NO uses claves de filtro en colecciones cuya lista de columnas no las declare, ni omitas el filtro de escuela cuando el jugador pida una escuela concreta.
4. Para LISTAR o pedir los MÁS PODEROSOS/MEJORES de `spells` (o de una escuela concreta):
   - NO pongas texto genérico ni el nombre de la colección en `search_text` (NUNCA pongas `"Tipo: arcano"` ni `"hechizos arcanos"` ni `"magia vil"` en `search_text`).
   - Deja `search_text` vacío/omitido, usa `filters` con el valor canónico EXACTO de escuela del catálogo (ej. `{"escuela": "arcano"}`, `{"escuela": "vil"}`, `{"escuela": "luz_sagrada"}`, `{"escuela": "sombras"}`) y usa `sort_by` con las columnas canónicas del catálogo (por ejemplo `"tipo_hechizo,coste_recurso"` o `"ranuras_hechizo"`) con `sort_order: "desc"` y `limit` acorde a la petición (por defecto 10).
5. En `runes`, usa `escuela` para las 12 escuelas de runa (incluyendo `agua`, `aire`, `fuego`, `tierra`) y `dominio` para los 9 dominios alineados con `spells` (ej. `{"dominio": "elemental"}`, nunca `{"escuela": "elemental"}`).
6. `heroics_examples` está en estado `draft`; solo establece `include_draft: true` si el jugador pide explícitamente consultar borradores/ejemplos en draft.
7. Usa `search_text` SOLO para buscar un nombre o palabra clave concreta que aparezca dentro de las celdas (por ejemplo `"Bola de fuego"` o `"Cojera"`). Si una pregunta analítica o comparativa menciona un hechizo concreto por nombre dentro de una escuela (por ejemplo "¿qué distingue a Imposición de Manos en Luz Sagrada?"), busca ese nombre exacto con `search_text` en lugar de volcar 10 filas de toda la escuela.
8. Si la pregunta es sobre cómo funciona una mecánica general de clase, recurso o regla narrativa del manual (por ejemplo: iniciativa, combate general, creación de ficha, Cordura, Abrazar las Sombras, Descanso o Umbrales), o pregunta por los **talentos** de atributos (los 42 talentos del manual NO están en las colecciones CSV de `rasgos`), NO llames a ninguna herramienta sobre `spells` ni otros catálogos y responde `"NO_CSV_NEEDED"` (salvo que el jugador pida explícitamente listar hechizos o consultar un hechizo concreto por nombre)."""

CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT = """Eres un selector de herramienta MongoDB para tablas CSV canónicas de un manual de rol.
Devuelve EXCLUSIVAMENTE un objeto JSON válido con la forma:
{"tool_calls": [{"name": "query_csv_collection", "arguments": {"collection": "...", "search_text": "...", "filters": {}, "sort_by": "...", "sort_order": "desc", "limit": 10, "include_draft": false}}]}
O para conteos exactos / desgloses agrupados / valores distintos:
{"tool_calls": [{"name": "count_catalog_stats", "arguments": {"collection": "...", "group_by_column": "...", "filters": {}, "include_distinct": false, "include_draft": false}}]}
Si la consulta NO requiere consultar ninguna tabla CSV de MongoDB, devuelve exactamente:
{"tool_calls": []}
Reglas:
1. Para preguntas de conteo total, desglose por columna o valores únicos ("¿cuántos hechizos hay por escuela?"), usa `count_catalog_stats`.
2. Usa `collection: "spells"` para cualquier consulta sobre hechizos, `collection: "runes"` para runas, `collection: "skills"` para habilidades, `collection: "rasgos"` para rasgos, `collection: "heroics_examples"` solo si se solicitan ejemplos draft (`include_draft: true`), o `"*"` para buscar en colecciones activas (solo en `query_csv_collection`).
3. Si el jugador pide LISTAR o los MÁS PODEROSOS de `spells` (ej. hechizos arcanos o magia vil), omite `search_text`, filtra por `{"escuela": "<valor canónico exacto>"}` (ej. `luz_sagrada`, `sombras`, `arcano`, `vil`) y usa `sort_by` con las columnas canónicas (`"tipo_hechizo,coste_recurso"` o `"ranuras_hechizo"`) y `sort_order: "desc"`.
4. En `runes`, usa `dominio: "elemental"` para agrupar runas elementales y `escuela` para `agua`/`aire`/`fuego`/`tierra`.
5. Usa `search_text` solo con el nombre concreto a buscar (sin prefijos como `"Tipo:"`).
6. Si la pregunta es sobre los **talentos** de atributos (los 42 talentos del manual NO están en `rasgos`), devuelve exactamente `{"tool_calls": []}`.
7. No devuelvas texto fuera del JSON."""


class CatalogStatsRequest(BaseModel):
    """Strict input schema for count_catalog_stats."""

    model_config = ConfigDict(extra="forbid")

    collection: str = Field(..., description="Nombre de colección CSV en MongoDB.")
    group_by_column: str | None = Field(
        default=None, description="Columna opcional permitida para agrupar."
    )
    filters: dict[str, str] | None = Field(
        default=None, description="Filtros opcionales por columnas permitidas."
    )
    include_distinct: bool = Field(
        default=False, description="Si es true, incluye valores distintos ordenados."
    )
    include_draft: bool = Field(
        default=False,
        description="Si es true, incluye registros en estado draft (ej. heroics_examples).",
    )

    @field_validator("collection", mode="before")
    @classmethod
    def _validate_collection(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("collection es obligatorio.")
        return value.strip()

    @field_validator("group_by_column", mode="before")
    @classmethod
    def _clean_group_by(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("group_by_column debe ser una cadena.")
        cleaned = value.strip()
        return cleaned or None


class CatalogStatsResult(BaseModel):
    """Structured response schema for count_catalog_stats."""

    model_config = ConfigDict(extra="forbid")

    collection: str
    total_count: int = Field(default=0, ge=0)
    group_by_column: str | None = None
    filters: dict[str, str] = Field(default_factory=dict)
    breakdown: dict[str, int] = Field(default_factory=dict)
    distinct_values: list[str] | None = None
    catalog_status: Literal["active", "draft"] | None = None
    error: str | None = None
    message: str | None = None

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)
_RANKING_HINT_RE = re.compile(
    r"\b(poderos\w*|fuert\w*|mejor\w*|mayor\w*|alto\w*|altas|top|caro\w*|costos\w*|potente\w*|dano|daño|maximo|maxima)\b",
    re.IGNORECASE,
)
_LISTING_HINT_RE = re.compile(
    r"\b(lista|listar|listame|listarme|listado|muestra|muestrame|dame\s+los|cuales\s+son|todos\s+los)\b",
    re.IGNORECASE,
)
_COL_PREFIX_RE = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9_\s]{1,30}:\s*")
_SEARCH_STOPWORDS = frozenset(
    {
        "de", "del", "la", "las", "el", "los", "un", "una", "unos", "unas",
        "y", "o", "en", "con", "por", "para", "mas", "menos", "tipo", "tipos",
        "hechizo", "hechizos", "spell", "spells", "runa", "runas", "habilidad",
        "habilidades", "rasgo", "rasgos", "poderoso", "poderosos", "poderosa",
        "poderosas", "fuerte", "fuertes", "mejor", "mejores", "listar", "lista",
        "listame", "listarme", "listado",
        "dame", "muestra", "muestrame", "cuales", "son", "top", "arcano", "arcanos",
        "arcana", "arcanas", "sombra", "sombras", "naturaleza", "elemental",
        "elementales", "nigromancia", "elune", "chi", "luz", "sagrada",
        "magia", "vil", "viles",
        "ocurre", "pasa", "sucede", "tiempo", "reutilizacion", "defensivo",
        "defensiva", "defensa", "emplea", "tirada", "falla", "fallo",
        "caracteristica", "distingue", "diferencia", "respecto", "convencional",
    }
)

# Canonical alias -> snake_case corpus label (only accepted if that value exists in live MongoDB).
_MAGIC_SCHOOL_ALIASES: dict[str, str] = {
    "arcano": "arcano",
    "arcanos": "arcano",
    "arcana": "arcano",
    "arcanas": "arcano",
    "magia arcana": "arcano",
    "vil": "vil",
    "viles": "vil",
    "magia vil": "vil",
    "fuego vil": "vil",
    "fel": "vil",
    "sombra": "sombras",
    "sombras": "sombras",
    "magia de sombras": "sombras",
    "magia de sombra": "sombras",
    "elune": "elune",
    "fe elune": "elune",
    "fe (elune)": "elune",
    "chi": "chi",
    "elemental": "elemental",
    "elementales": "elemental",
    "magia elemental": "elemental",
    "luz": "luz_sagrada",
    "luz sagrada": "luz_sagrada",
    "fe luz": "luz_sagrada",
    "fe (luz)": "luz_sagrada",
    "naturaleza": "naturaleza",
    "magia de naturaleza": "naturaleza",
    "nigromancia": "nigromancia",
    "nigromantico": "nigromancia",
    "nigromantica": "nigromancia",
    "nigromanticos": "nigromancia",
    "nigromanticas": "nigromancia",
}

# Functional descriptors/tiers/mechanics that after "hechizos de ..." are NOT magic school names.
_NON_SCHOOL_DESCRIPTORS = frozenset(
    {
        "ataque", "area", "dano", "curacion", "sanacion", "defensa", "defensivo",
        "defensivos", "defensiva", "defensivas", "ofensivo", "ofensivos", "ofensiva",
        "ofensivas", "utilidad", "apoyo", "soporte", "control", "movilidad",
        "combate", "escudo", "escudos", "fuego", "hielo", "rayo", "viento",
        "tierra", "agua", "veneno", "sangrado", "curar", "proteccion",
        "nivel", "niveles", "rango", "rangos", "truco", "trucos", "rapido",
        "rapidos", "basico", "basicos", "potente", "potentes", "cataclismo",
        "coste", "mana", "espiritu", "cordura", "poder", "accion", "acciones",
        "turno", "turnos", "ejemplo", "ejemplos", "manual", "catalogo", "tabla",
        "lista", "tipo", "tipos", "clase", "clases", "todos", "todas", "todo",
        "mas", "menos", "mejor", "mejores", "poderoso", "poderosos", "mayor",
        "rango", "hechizo", "hechizos", "un", "una", "este", "esta", "eso",
        "esa", "mi", "tu", "su", "este", "ese", "esa", "algun", "alguna",
        "invocacion", "invocaciones", "canalizable", "canalizables", "instantaneo",
    }
)

_MAGIC_TYPE_PHRASE_RE = re.compile(
    r"\bmagia\s+(?:de\s+(?:la\s+|los\s+|las\s+)?|del\s+)?([a-z0-9]+(?:\s+[a-z0-9]+)?)",
    re.IGNORECASE,
)
_SPELLS_DE_PHRASE_RE = re.compile(
    r"\b(?P<noun>hechizos?|conjuros?|sortilegios?|spells?|runas?)\s+de(?:l)?\s+"
    r"(?:la\s+|los\s+|las\s+|el\s+|lo\s+)?"
    r"(?P<escuela>(?:escuela|dominio)\s+(?:de(?:l)?\s+(?:la\s+|los\s+|las\s+|el\s+|lo\s+)?)?)?"
    r"(?P<phrase>[a-z0-9]+(?:\s+[a-z0-9]+)?)",
    re.IGNORECASE,
)
_SPELLS_ADJ_RE = re.compile(
    r"\b(?:hechizos?|conjuros?|sortilegios?|spells?|runas?)\s+([a-z0-9]+)\b",
    re.IGNORECASE,
)
_TRAILING_CLAUSE_STOPWORDS = frozenset(
    {
        "mas", "menos", "del", "de", "la", "el", "los", "las", "y", "o", "en",
        "con", "por", "para", "que", "cual", "cuales", "como", "top", "nivel",
        "poderoso", "poderosos", "poderosa", "poderosas", "fuerte", "fuertes",
        "mejor", "mejores", "existe", "existen", "hay", "tiene", "tienen",
        "son", "es", "se", "un", "una",
    }
)


_MAGIC_SCHOOL_SLUG_ALIASES: dict[str, tuple[str, ...]] = {
    "arcano": ("magia arcana",),
    "vil": ("magia vil",),
    "sombras": ("sombra",),
    "luz_sagrada": ("luz",),
}


def _norm_school_token(value: str) -> str:
    return re.sub(r"[_\s]+", " ", _strip_accents(value.strip().lower())).strip()


def _trim_phrase_trailing_noise(phrase: str) -> str:
    words = phrase.split()
    while words and words[-1] in _TRAILING_CLAUSE_STOPWORDS:
        words.pop()
    return " ".join(words).strip()


def _match_school_against_registered(
    candidate: str,
    registered_schools: list[str],
    registered_types: list[str] | None = None,
    *,
    target_field: str = "escuela",
) -> tuple[str, str] | None:
    """Match a normalized school/domain/type candidate against live registered values.

    Returns (target_field, exact_label) or ("tipo", exact_label), or None if not registered.
    """
    norm_cand = _norm_school_token(candidate)
    if not norm_cand:
        return None

    school_lookup = {_norm_school_token(s): s for s in registered_schools if s and s.strip()}
    if norm_cand in school_lookup:
        return (target_field, school_lookup[norm_cand])

    canonical = _MAGIC_SCHOOL_ALIASES.get(norm_cand)
    if canonical:
        canonical_norm = _norm_school_token(canonical)
        if canonical_norm in school_lookup:
            return (target_field, school_lookup[canonical_norm])
        for legacy_alias in _MAGIC_SCHOOL_SLUG_ALIASES.get(canonical, ()):
            if legacy_alias in school_lookup:
                return (target_field, school_lookup[legacy_alias])

    if registered_types:
        type_lookup = {_norm_school_token(t): t for t in registered_types if t and t.strip()}
        if norm_cand in type_lookup:
            return ("tipo", type_lookup[norm_cand])

    return None


def resolve_requested_magic_school(
    query: str,
    registered_schools: list[str],
    registered_types: list[str] | None = None,
) -> tuple[str | None, dict[str, str] | None]:
    """Deterministically detect if a query asks for a specific magic school and validate it.

    Returns:
      - ("registered", {"escuela": "<exact>"}) if a registered school/type matches.
      - ("unregistered", None) if the query explicitly asks for a magic type not in MongoDB.
      - (None, None) if the query does not specify a magic school.
    """
    norm_q = _norm_school_token(query or "")
    if not norm_q:
        return None, None

    # 1. Explicit "magia <X>" phrases (highest precision: almost always a magic category).
    for match in _MAGIC_TYPE_PHRASE_RE.finditer(norm_q):
        raw_phrase = _trim_phrase_trailing_noise(match.group(1))
        if not raw_phrase:
            continue
        first_word = raw_phrase.split()[0]
        if first_word in _NON_SCHOOL_DESCRIPTORS and len(raw_phrase.split()) == 1:
            continue
        # Try full phrase ("magia vil" or "vil"), then single word
        for cand in (f"magia {raw_phrase}", raw_phrase, first_word):
            matched = _match_school_against_registered(cand, registered_schools, registered_types)
            if matched:
                field, label = matched
                return "registered", {field: label}
        return "unregistered", None

    # 2. Explicit "hechizo(s) de <X>" / "runas de (dominio) <X>" phrases (skip functional descriptors and singular spell-name lookups).
    for match in _SPELLS_DE_PHRASE_RE.finditer(norm_q):
        noun = match.group("noun").lower()
        is_plural = noun.endswith("s")
        prefix_kw = (match.group("escuela") or "").strip().lower()
        has_escuela = bool(prefix_kw)
        target_field = "dominio" if prefix_kw.startswith("dominio") else "escuela"
        raw_phrase = _trim_phrase_trailing_noise(match.group("phrase"))
        if not raw_phrase:
            continue
        first_word = raw_phrase.split()[0]
        if first_word == "magia":
            # Already handled by rule 1
            continue
        if first_word in _NON_SCHOOL_DESCRIPTORS:
            continue
        if first_word.isdigit():
            continue
        for cand in (raw_phrase, first_word):
            matched = _match_school_against_registered(
                cand,
                registered_schools,
                registered_types,
                target_field=target_field,
            )
            if matched:
                field, label = matched
                return "registered", {field: label}
        # Only fail closed for explicit "escuela <X>" / "dominio <X>" or plural "hechizos de <X>";
        # singular "hechizo de <nombre>" may be a specific spell lookup (e.g. "bola de fuego").
        if (has_escuela or is_plural) and re.match(r"^[a-z]+$", first_word) and len(first_word) >= 3:
            return "unregistered", None

    # 3. Known school adjectives immediately after "hechizos <adj>" (e.g., "hechizos viles", "hechizos arcanos").
    for match in _SPELLS_ADJ_RE.finditer(norm_q):
        adj = match.group(1)
        if adj in _NON_SCHOOL_DESCRIPTORS:
            continue
        if adj in _MAGIC_SCHOOL_ALIASES:
            matched = _match_school_against_registered(adj, registered_schools, registered_types)
            if matched:
                field, label = matched
                return "registered", {field: label}
            return "unregistered", None

    # 4. Standalone school alias/name anywhere in a spell or rune query (e.g. "top 5 hechizos ... chi").
    if re.search(r"\b(hechizos?|conjuros?|sortilegios?|spells?|runas?)\b", norm_q):
        for school in registered_schools:
            s_norm = _norm_school_token(school)
            if s_norm and re.search(rf"\b{re.escape(s_norm)}\b", norm_q):
                return "registered", {"escuela": school}
        for alias in sorted(_MAGIC_SCHOOL_ALIASES.keys(), key=len, reverse=True):
            if re.search(rf"\b{re.escape(alias)}\b", norm_q):
                matched = _match_school_against_registered(alias, registered_schools, registered_types)
                if matched:
                    field, label = matched
                    return "registered", {field: label}
                return "unregistered", None

    return None, None


def _extract_primary_entry_name(row: dict[str, Any]) -> str:
    for key in ("Nombre", "nombre", "Rasgo", "rasgo", "Name", "name", "Hechizo", "Habilidad", "Titulo"):
        val = row.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    for key, val in row.items():
        if key.startswith("_"):
            continue
        if val is not None and str(val).strip():
            return str(val).strip()
    return f"Fila {row.get('_row_number', 0)}"


def build_csv_row_search_result(
    *,
    meta: dict[str, Any],
    row: dict[str, Any],
    score: float = 1.0,
) -> SearchResult:
    """Convert an exact or token-matched MongoDB CSV row into a verified SearchResult for the RAG evidence pipeline."""
    doc_id = str(row.get("_doc_id") or meta.get("doc_id") or meta.get("collection_name") or "csv_data")
    filename = str(row.get("_source_file") or meta.get("filename") or f"{doc_id}.csv")
    row_number = int(row.get("_row_number") or 0)
    entry_name = _extract_primary_entry_name(row)

    clean_fields = {
        k: str(v).strip()
        for k, v in row.items()
        if not k.startswith("_") and v is not None and str(v).strip()
    }
    row_ref = f"Fila {row_number} ({entry_name})" if row_number > 0 else entry_name
    fuente = format_fuente(filename, row_ref)
    tipo = infer_tipo(doc_id, row=clean_fields)
    categoria = infer_categoria(doc_id)
    nivel_rango = infer_nivel_rango(row=clean_fields)
    version = infer_version(filename)

    payload = build_validated_payload(
        doc_id=doc_id,
        tipo=tipo,
        categoria=categoria,
        nivel_rango=nivel_rango,
        fuente=fuente,
        version=version,
    )

    field_parts = [f"{col}: {val}" for col, val in clean_fields.items()]
    text = f"{entry_name} | " + " | ".join(field_parts)

    chunk_index = max(0, row_number)
    return SearchResult(
        chunk_id=f"mongodb_csv_{doc_id}:{chunk_index}",
        text=text,
        score=score,
        payload=payload,
    )


class MongoCsvTool:
    """Tool allowing the LLM to inspect and query CSV collections stored in MongoDB."""

    def __init__(self, store: CsvCatalogStore, *, max_rows_per_query: int = 15) -> None:
        self.store = store
        self.max_rows_per_query = max(1, min(int(max_rows_per_query), 50))

    @staticmethod
    def get_tool_definitions() -> list[dict[str, Any]]:
        """Return OpenAI/Ollama-compatible tool definitions for querying MongoDB CSV collections."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "list_csv_collections",
                    "description": (
                        "Lista todas las tablas CSV almacenadas en MongoDB con su nombre de colección, "
                        "archivo original, columnas disponibles y cantidad de filas."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "query_csv_collection",
                    "description": (
                        "Consulta filas exactas de una colección CSV canónica en MongoDB "
                        "(spells, skills, runes, rasgos, heroics_examples)."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "collection": {
                                "type": "string",
                                "description": (
                                    "Colección activa ('spells', 'skills', 'runes', 'rasgos'), "
                                    "'heroics_examples' (estado draft) o '*' para buscar en colecciones activas."
                                ),
                            },
                            "search_text": {
                                "type": "string",
                                "description": (
                                    "Texto o nombre concreto a buscar en campos de texto libre "
                                    "(insensible a mayúsculas y tildes)."
                                ),
                            },
                            "filters": {
                                "type": "object",
                                "description": (
                                    "Filtros por nombres de columna canónicos exactos (insensible a mayúsculas y tildes). "
                                    "Ej.: {'escuela': 'luz_sagrada', 'tipo_hechizo': 'potente'} o {'dominio': 'elemental'}."
                                ),
                                "additionalProperties": {"type": "string"},
                            },
                            "sort_by": {
                                "type": "string",
                                "description": (
                                    "Columna(s) canónicas para ordenar (separadas por coma), "
                                    "ej. 'tipo_hechizo,coste_recurso' o 'ranuras_hechizo'."
                                ),
                            },
                            "sort_order": {
                                "type": "string",
                                "enum": ["desc", "asc"],
                                "description": "Dirección de ordenación: 'desc' (mayor a menor, por defecto) o 'asc'.",
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Máximo de filas (1..50, por defecto 15).",
                            },
                            "include_draft": {
                                "type": "boolean",
                                "description": (
                                    "Si es true, permite consultar registros en estado draft "
                                    "(ej. heroics_examples). Por defecto false."
                                ),
                            },
                        },
                        "required": [],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "count_catalog_stats",
                    "description": (
                        "Calcula conteos exactos totales, desgloses agrupados y valores distintos "
                        "sobre una colección CSV canónica en MongoDB."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "collection": {
                                "type": "string",
                                "description": (
                                    "Nombre de colección CSV en MongoDB (ej. 'spells', 'skills', 'runes', 'rasgos')."
                                ),
                            },
                            "group_by_column": {
                                "type": "string",
                                "description": (
                                    "Columna canónica permitida para agrupar o listar valores distintos."
                                ),
                            },
                            "filters": {
                                "type": "object",
                                "additionalProperties": {"type": "string"},
                                "description": (
                                    "Filtros exactos por columnas canónicas permitidas "
                                    "(o token completo en columnas multivalor)."
                                ),
                            },
                            "include_distinct": {
                                "type": "boolean",
                                "description": (
                                    "Si es true, incluye la lista ordenada y sin duplicados "
                                    "de valores de group_by_column."
                                ),
                            },
                            "include_draft": {
                                "type": "boolean",
                                "description": (
                                    "Si es true, incluye registros en estado draft. Por defecto false."
                                ),
                            },
                        },
                        "required": ["collection"],
                    },
                },
            },
        ]

    async def execute(
        self,
        tool_name: str,
        arguments: Any = None,
        *,
        tool_call_id: str | None = None,
        user_query_hint: str = "",
    ) -> tuple[str, list[SearchResult]]:
        """Execute a tool call and return (json_result_for_llm, verified_search_results)."""
        resolved_call_id = (tool_call_id or "").strip() or uuid.uuid4().hex
        if arguments is not None and not isinstance(arguments, dict):
            evt = build_harness_event(
                event="tool_execution",
                failure_type="structural",
                layer="tool_guard",
                reason="invalid_tool_args",
                tool_call_id=resolved_call_id,
                tool_name=tool_name,
            )
            logger.bind(**evt).warning("MongoCsvTool rejected malformed non-dict arguments")
            return (
                json.dumps(
                    {
                        "error": "invalid_arguments",
                        "tool_call_id": resolved_call_id,
                        "tool_name": tool_name,
                        "details": "Los argumentos deben ser un objeto JSON válido.",
                        "rows": [],
                    },
                    ensure_ascii=False,
                ),
                [],
            )
        args = arguments if isinstance(arguments, dict) else {}

        if tool_name == "list_csv_collections":
            collections = await self.store.list_collections()
            summary = [
                {
                    "collection_name": c.get("collection_name"),
                    "filename": c.get("filename"),
                    "status": c.get("status", "active"),
                    "row_count": c.get("row_count", 0),
                    "columns": c.get("columns", []),
                    "sample_entries": c.get("sample_entries", [])[:5],
                }
                for c in collections
                if _strip_accents(str(c.get("collection_name") or "").lower()) not in SUPERSEDED_CATALOG_IDS
            ]
            return json.dumps({"collections": summary}, ensure_ascii=False), []

        if tool_name == "count_catalog_stats":
            return await self._execute_count_catalog_stats(args, tool_call_id=resolved_call_id)

        if tool_name == "query_csv_collection":
            collection = str(args.get("collection") or "*").strip() or "*"
            include_draft = bool(args.get("include_draft", False))
            search_text_raw = args.get("search_text")
            search_text = str(search_text_raw).strip() if search_text_raw is not None else None
            if search_text == "":
                search_text = None

            raw_filters = args.get("filters")
            filters: dict[str, str] | None = None
            if raw_filters is not None and not isinstance(raw_filters, dict):
                evt = build_harness_event(
                    event="tool_execution",
                    failure_type="structural",
                    layer="tool_guard",
                    reason="invalid_tool_args",
                    tool_call_id=resolved_call_id,
                    tool_name=tool_name,
                )
                logger.bind(**evt).warning("MongoCsvTool rejected malformed filters parameter")
                return (
                    json.dumps(
                        {
                            "error": "invalid_arguments",
                            "tool_call_id": resolved_call_id,
                            "tool_name": tool_name,
                            "details": "El parámetro 'filters' debe ser un diccionario.",
                            "rows": [],
                        },
                        ensure_ascii=False,
                    ),
                    [],
                )
            if isinstance(raw_filters, dict):
                cleaned_f: dict[str, str] = {}
                rejected_keys: list[str] = []
                for k, v in raw_filters.items():
                    key = str(k or "").strip()
                    if not key or key.startswith("_") or key.startswith("$"):
                        rejected_keys.append(key or "<empty>")
                        continue
                    if v is not None and str(v).strip():
                        cleaned_f[key] = str(v).strip()
                if rejected_keys:
                    evt = build_harness_event(
                        event="tool_execution",
                        failure_type="security",
                        layer="tool_guard",
                        reason="disallowed_filter_column",
                        tool_call_id=resolved_call_id,
                        tool_name=tool_name,
                        rejected_keys=rejected_keys,
                    )
                    logger.bind(**evt).warning("MongoCsvTool rejected disallowed reserved filter keys")
                    return (
                        json.dumps(
                            {
                                "error": "invalid_column",
                                "tool_call_id": resolved_call_id,
                                "tool_name": tool_name,
                                "rejected_columns": rejected_keys,
                                "message": (
                                    f"Columna(s) no permitida(s) o reservada(s): "
                                    f"{', '.join(rejected_keys)}."
                                ),
                                "rows": [],
                            },
                            ensure_ascii=False,
                        ),
                        [],
                    )
                if cleaned_f:
                    filters = cleaned_f

            sort_by_raw = args.get("sort_by")
            sort_by = str(sort_by_raw).strip() if sort_by_raw is not None and str(sort_by_raw).strip() else None
            sort_order = str(args.get("sort_order") or "desc").strip().lower()
            if sort_order not in ("asc", "desc"):
                sort_order = "desc"

            raw_limit = args.get("limit", self.max_rows_per_query)
            try:
                limit = max(1, min(int(raw_limit), 50))
            except (TypeError, ValueError):
                limit = self.max_rows_per_query

            if collection == "*":
                if not search_text and not filters and not sort_by:
                    return (
                        json.dumps(
                            {
                                "error": "Especifica 'collection', 'search_text', 'filters' o 'sort_by' para buscar en los CSV.",
                                "rows": [],
                            },
                            ensure_ascii=False,
                        ),
                        [],
                    )
                if search_text and not filters and not sort_by and not include_draft:
                    grouped = await self.store.search_all_collections(
                        search_text=search_text,
                        limit_per_collection=min(5, limit),
                        max_total=limit,
                    )
                else:
                    grouped = []
                    total_found = 0
                    for col_meta in await self.store.list_collections():
                        if total_found >= limit:
                            break
                        if str(col_meta.get("status") or "active") == "draft" and not include_draft:
                            continue
                        _, matched_rows = await self.store.query_collection(
                            str(col_meta["collection_name"]),
                            search_text=search_text,
                            filters=filters,
                            sort_by=sort_by,
                            sort_order=sort_order,
                            limit=limit - total_found,
                            include_draft=include_draft,
                        )
                        if matched_rows:
                            grouped.append((col_meta, matched_rows))
                            total_found += len(matched_rows)
                results_payload: list[dict[str, Any]] = []
                evidence: list[SearchResult] = []
                for meta, rows in grouped:
                    clean_rows = [
                        {k: v for k, v in row.items() if not k.startswith("_")} for row in rows
                    ]
                    results_payload.append(
                        {
                            "collection": meta.get("collection_name"),
                            "filename": meta.get("filename"),
                            "rows": clean_rows,
                        }
                    )
                    for row in rows:
                        evidence.append(build_csv_row_search_result(meta=meta, row=row))
                return (
                    json.dumps(
                        {
                            "collection": "*",
                            "total_returned": len(evidence),
                            "matches": results_payload,
                        },
                        ensure_ascii=False,
                    ),
                    evidence,
                )

            norm_col_hint = _strip_accents(collection.lower()).replace(".csv", "").replace("-", "_").replace(" ", "_")
            meta = (
                None
                if norm_col_hint in SUPERSEDED_CATALOG_IDS
                else await self.store.resolve_collection_metadata(collection)
            )
            if meta is None:
                available = [
                    c.get("collection_name")
                    for c in await self.store.list_collections()
                    if _strip_accents(str(c.get("collection_name") or "").lower()) not in SUPERSEDED_CATALOG_IDS
                ]
                return (
                    json.dumps(
                        {
                            "error": "collection_not_found",
                            "tool_call_id": resolved_call_id,
                            "tool_name": tool_name,
                            "details": f"Colección '{collection}' no encontrada.",
                            "available_collections": available,
                            "rows": [],
                        },
                        ensure_ascii=False,
                    ),
                    [],
                )

            resolved_cname = str(meta.get("collection_name") or collection)
            catalog_status: Literal["active", "draft"] = (
                "draft" if str(meta.get("status") or "active") == "draft" else "active"
            )

            if filters:
                allowed_filters, rejected_cols = self.store.validate_filter_columns(
                    list(meta.get("columns") or []),
                    filters,
                )
                if rejected_cols:
                    evt = build_harness_event(
                        event="tool_execution",
                        failure_type="validation",
                        layer="tool_guard",
                        reason="disallowed_filter_column",
                        tool_call_id=resolved_call_id,
                        tool_name=tool_name,
                        rejected_keys=rejected_cols,
                    )
                    logger.bind(**evt).warning("MongoCsvTool rejected unknown/disallowed filter columns")
                    return (
                        json.dumps(
                            {
                                "error": "invalid_column",
                                "tool_call_id": resolved_call_id,
                                "tool_name": tool_name,
                                "collection": resolved_cname,
                                "rejected_columns": rejected_cols,
                                "message": (
                                    f"Columna(s) no permitida(s) o desconocida(s) en '{resolved_cname}': "
                                    f"{', '.join(rejected_cols)}."
                                ),
                                "rows": [],
                            },
                            ensure_ascii=False,
                        ),
                        [],
                    )
                filters = allowed_filters or None

            if catalog_status == "draft" and not include_draft:
                draft_notice = (
                    f"El catálogo '{resolved_cname}' está en estado 'draft' (borrador). "
                    "No se devuelven registros activos a menos que se solicite explícitamente include_draft=true."
                )
                return (
                    json.dumps(
                        {
                            "collection": resolved_cname,
                            "filename": meta.get("filename"),
                            "catalog_status": "draft",
                            "total_returned": 0,
                            "rows": [],
                            "error": None,
                            "message": draft_notice,
                        },
                        ensure_ascii=False,
                    ),
                    [],
                )

            if filters:
                filters, magic_err = await self._validate_and_normalize_magic_filters(
                    resolved_cname=resolved_cname,
                    filters=filters,
                    tool_name=tool_name,
                    tool_call_id=resolved_call_id,
                )
                if magic_err is not None:
                    magic_err["rows"] = []
                    return json.dumps(magic_err, ensure_ascii=False), []

            query_started_at = time.perf_counter()
            meta, rows = await self.store.query_collection(
                collection,
                search_text=search_text,
                filters=filters,
                sort_by=sort_by,
                sort_order=sort_order,
                limit=limit,
                include_draft=include_draft,
            )
            execution_ms = round((time.perf_counter() - query_started_at) * 1000.0, 2)
            row_hashes = [str(r.get("_row_hash")) for r in rows if r.get("_row_hash")]
            audit_evt = build_harness_event(
                event="csv_tool_query_audit",
                failure_type=None,
                layer="mongo_csv_tool",
                reason="ok" if rows else "no_match",
                tool_call_id=resolved_call_id,
                tool_name=tool_name,
                collection=str((meta or {}).get("collection_name") or collection),
                filters=filters or {},
                limit=limit,
                execution_ms=execution_ms,
                doc_count=len(rows),
                row_hashes=row_hashes[:50],
            )
            logger.bind(**audit_evt).info("CSV tool query executed")

            fallback_note: str | None = None
            row_score: float = 1.0
            if not rows and (search_text or filters):
                # Do NOT fall back to arbitrary top rows when a specific entity or filter has no literal match.
                fallback_note = f"Sin coincidencia literal para '{search_text or filters}'."

            evidence = [build_csv_row_search_result(meta=meta, row=row, score=row_score) for row in rows]
            clean_rows = [{k: v for k, v in row.items() if not k.startswith("_")} for row in rows]
            payload_out: dict[str, Any] = {
                "collection": meta.get("collection_name"),
                "filename": meta.get("filename"),
                "total_returned": len(clean_rows),
                "rows": clean_rows,
            }
            if fallback_note:
                payload_out["note"] = fallback_note
            return json.dumps(payload_out, ensure_ascii=False), evidence

        return (
            json.dumps(
                {
                    "error": "unknown_tool",
                    "tool_call_id": resolved_call_id,
                    "tool_name": tool_name,
                    "details": f"Herramienta desconocida: '{tool_name}'.",
                    "rows": [],
                },
                ensure_ascii=False,
            ),
            [],
        )

    async def _validate_and_normalize_magic_filters(
        self,
        *,
        resolved_cname: str,
        filters: dict[str, str],
        tool_name: str,
        tool_call_id: str,
    ) -> tuple[dict[str, str], dict[str, Any] | None]:
        """Validate and normalize spells.escuela, runes.escuela, and runes.dominio filters."""
        normalized = dict(filters)
        if resolved_cname == UNIFIED_SPELLS_COLLECTION:
            escuela_key = next((k for k in normalized if _strip_accents(k.lower()) == "escuela"), None)
            if escuela_key is not None:
                registered_schools, registered_types = await self._get_registered_spell_values()
                matched_school = _match_school_against_registered(
                    normalized[escuela_key],
                    registered_schools,
                    registered_types,
                    target_field=escuela_key,
                )
                if matched_school is None and (registered_schools or registered_types):
                    return (
                        normalized,
                        {
                            "error": "unregistered_magic_type",
                            "tool_call_id": tool_call_id,
                            "tool_name": tool_name,
                            "details": (
                                f"La escuela de magia '{normalized[escuela_key]}' no está registrada en 'spells'."
                            ),
                            "registered_schools": registered_schools,
                        },
                    )
                if matched_school is not None:
                    target_field, exact_label = matched_school
                    normalized.pop(escuela_key, None)
                    normalized[target_field] = exact_label

        elif resolved_cname == "runes":
            registered_rune_schools, registered_rune_domains = await self._get_registered_rune_values()
            escuela_key = next((k for k in normalized if _strip_accents(k.lower()) == "escuela"), None)
            if escuela_key is not None:
                raw_esc = normalized[escuela_key]
                if _norm_school_token(raw_esc) == "elemental":
                    return (
                        normalized,
                        {
                            "error": "unregistered_magic_type",
                            "tool_call_id": tool_call_id,
                            "tool_name": tool_name,
                            "details": (
                                "En 'runes', 'elemental' no es un valor válido de 'escuela'. "
                                "Usa el campo 'dominio' con valor 'elemental' (o filtra 'escuela' por 'agua', 'aire', 'fuego' o 'tierra')."
                            ),
                            "message": (
                                "En 'runes', 'elemental' pertenece al campo 'dominio', no a 'escuela'."
                            ),
                            "registered_schools": registered_rune_schools,
                            "registered_domains": registered_rune_domains,
                        },
                    )
                matched_esc = _match_school_against_registered(
                    raw_esc,
                    registered_rune_schools,
                    target_field=escuela_key,
                )
                if matched_esc is None and registered_rune_schools:
                    return (
                        normalized,
                        {
                            "error": "unregistered_magic_type",
                            "tool_call_id": tool_call_id,
                            "tool_name": tool_name,
                            "details": f"La escuela '{raw_esc}' no está registrada en 'runes'.",
                            "registered_schools": registered_rune_schools,
                            "registered_domains": registered_rune_domains,
                        },
                    )
                if matched_esc is not None:
                    target_field, exact_label = matched_esc
                    normalized.pop(escuela_key, None)
                    normalized[target_field] = exact_label

            dominio_key = next((k for k in normalized if _strip_accents(k.lower()) == "dominio"), None)
            if dominio_key is not None:
                raw_dom = normalized[dominio_key]
                matched_dom = _match_school_against_registered(
                    raw_dom,
                    registered_rune_domains,
                    target_field=dominio_key,
                )
                if matched_dom is None and registered_rune_domains:
                    return (
                        normalized,
                        {
                            "error": "unregistered_magic_type",
                            "tool_call_id": tool_call_id,
                            "tool_name": tool_name,
                            "details": f"El dominio '{raw_dom}' no está registrado en 'runes'.",
                            "registered_domains": registered_rune_domains,
                        },
                    )
                if matched_dom is not None:
                    target_field, exact_label = matched_dom
                    normalized.pop(dominio_key, None)
                    normalized[target_field] = exact_label

        return normalized, None

    async def _execute_count_catalog_stats(
        self,
        args: dict[str, Any],
        *,
        tool_call_id: str,
    ) -> tuple[str, list[SearchResult]]:
        try:
            req = CatalogStatsRequest.model_validate(args)
        except ValidationError as exc:
            evt = build_harness_event(
                event="tool_execution",
                failure_type="structural",
                layer="tool_guard",
                reason="invalid_tool_args",
                tool_call_id=tool_call_id,
                tool_name="count_catalog_stats",
            )
            logger.bind(**evt).warning(f"count_catalog_stats rejected invalid args: {exc}")
            return (
                json.dumps(
                    {
                        "error": "invalid_arguments",
                        "tool_call_id": tool_call_id,
                        "tool_name": "count_catalog_stats",
                        "message": "Los argumentos para count_catalog_stats no son válidos.",
                        "total_count": 0,
                        "breakdown": {},
                    },
                    ensure_ascii=False,
                ),
                [],
            )

        meta = await self.store.resolve_collection_metadata(req.collection)
        if meta is None:
            available = [
                c.get("collection_name")
                for c in await self.store.list_collections()
                if _strip_accents(str(c.get("collection_name") or "").lower()) not in SUPERSEDED_CATALOG_IDS
            ]
            return (
                json.dumps(
                    {
                        "error": "collection_not_found",
                        "tool_call_id": tool_call_id,
                        "tool_name": "count_catalog_stats",
                        "available_collections": available,
                        "message": f"Colección '{req.collection}' no encontrada.",
                        "total_count": 0,
                        "breakdown": {},
                    },
                    ensure_ascii=False,
                ),
                [],
            )

        resolved_cname = str(meta.get("collection_name") or req.collection)
        catalog_status: Literal["active", "draft"] = (
            "draft" if str(meta.get("status") or "active") == "draft" else "active"
        )
        filters_to_use = dict(req.filters) if req.filters else None
        if filters_to_use:
            allowed_filters, rejected_cols = self.store.validate_filter_columns(
                list(meta.get("columns") or []),
                filters_to_use,
            )
            if not rejected_cols and allowed_filters:
                filters_to_use, magic_err = await self._validate_and_normalize_magic_filters(
                    resolved_cname=resolved_cname,
                    filters=allowed_filters,
                    tool_name="count_catalog_stats",
                    tool_call_id=tool_call_id,
                )
                if magic_err is not None:
                    magic_err.update(
                        {
                            "collection": resolved_cname,
                            "total_count": 0,
                            "breakdown": {},
                        }
                    )
                    return json.dumps(magic_err, ensure_ascii=False), []

        started_at = time.perf_counter()
        try:
            agg = await self.store.aggregate_collection(
                req.collection,
                group_by_column=req.group_by_column,
                filters=filters_to_use,
                include_distinct=req.include_distinct,
                include_draft=req.include_draft,
            )
        except Exception as exc:  # noqa: BLE001 - controlled service error
            logger.bind(
                event="csv_stats_tool",
                error="service_unavailable",
                tool_call_id=tool_call_id,
            ).warning(f"count_catalog_stats failed: {exc}")
            result = CatalogStatsResult(
                collection=str(meta.get("collection_name") or req.collection),
                total_count=0,
                group_by_column=req.group_by_column,
                filters=req.filters or {},
                breakdown={},
                distinct_values=None,
                catalog_status=catalog_status,
                error="service_unavailable",
                message="El servicio de catálogo tabular no está disponible en este momento.",
            )
            return json.dumps(result.model_dump(mode="json"), ensure_ascii=False), []

        rejected_cols = list(agg.get("rejected_columns") or [])
        if rejected_cols:
            return (
                json.dumps(
                    {
                        "error": "invalid_column",
                        "rejected_columns": rejected_cols,
                        "message": (
                            f"Columna(s) no permitida(s) o desconocida(s): "
                            f"{', '.join(rejected_cols)}."
                        ),
                        "collection": agg["collection"],
                        "total_count": 0,
                        "breakdown": {},
                    },
                    ensure_ascii=False,
                ),
                [],
            )

        draft_message: str | None = None
        if catalog_status == "draft" and not req.include_draft:
            draft_message = (
                f"El catálogo '{agg['collection']}' está en estado 'draft' (borrador). "
                "No se devuelven registros activos a menos que se solicite explícitamente include_draft=true."
            )

        execution_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
        result = CatalogStatsResult(
            collection=str(agg["collection"]),
            total_count=int(agg["total_count"]),
            group_by_column=agg.get("group_by_column"),
            filters=dict(agg.get("filters") or {}),
            breakdown=dict(agg.get("breakdown") or {}),
            distinct_values=agg.get("distinct_values"),
            catalog_status=catalog_status,
            error=None,
            message=draft_message,
        )
        logger.bind(
            event="csv_stats_tool",
            tool_call_id=tool_call_id,
            collection=result.collection,
            total_count=result.total_count,
            group_by_column=result.group_by_column,
            execution_ms=execution_ms,
        ).info("count_catalog_stats executed")

        payload_json = json.dumps(result.model_dump(mode="json"), ensure_ascii=False)
        evidence_lines = [
            f"Estadísticas exactas de la colección '{result.collection}':",
            f"- Total de registros coincidentes: {result.total_count}",
        ]
        if result.filters:
            evidence_lines.append(f"- Filtros aplicados: {json.dumps(result.filters, ensure_ascii=False)}")
        if result.group_by_column and result.breakdown:
            evidence_lines.append(f"- Desglose por '{result.group_by_column}':")
            for k, v in result.breakdown.items():
                evidence_lines.append(f"  - {k}: {v}")
        if result.distinct_values is not None:
            evidence_lines.append(
                f"- Valores distintos ({len(result.distinct_values)}): "
                f"{', '.join(result.distinct_values)}"
            )

        doc_id = str(meta.get("doc_id") or result.collection)
        filename = str(meta.get("filename") or f"{doc_id}.csv")
        stats_payload = build_validated_payload(
            doc_id=doc_id,
            tipo=infer_tipo(doc_id),
            categoria=infer_categoria(doc_id),
            nivel_rango="general",
            fuente=format_fuente(filename, "Estadísticas exactas del catálogo"),
            version=infer_version(filename),
        )
        evidence_item = SearchResult(
            chunk_id=f"mongodb_csv_stats_{result.collection}:{uuid.uuid4().hex[:8]}",
            text="\n".join(evidence_lines),
            score=1.0,
            payload=stats_payload,
        )
        return payload_json, [evidence_item]

    async def build_catalog_summary_text(self) -> str:
        """Build a concise summary of available MongoDB CSV collections (and live spell/rune schools)."""
        collections = await self.store.list_collections()
        if not collections:
            return ""
        lines = ["[COLECCIONES CSV DISPONIBLES EN MONGODB]"]
        for c in collections:
            cname = str(c.get("collection_name", ""))
            if _strip_accents(cname.lower()) in SUPERSEDED_CATALOG_IDS:
                continue
            raw_cols = list(c.get("columns") or [])
            cols = ", ".join(raw_cols)
            count = c.get("row_count", 0)
            status = str(c.get("status") or "active")
            status_tag = " [estado: draft; requiere include_draft=true]" if status == "draft" else ""
            line = f"- {cname} ({count} filas){status_tag} | Columnas filtrables: {cols}"
            if cname == UNIFIED_SPELLS_COLLECTION:
                col_norms = {_strip_accents(str(col).lower()) for col in raw_cols}
                schools, types = await self._get_registered_spell_values()
                extras: list[str] = []
                if schools and "escuela" in col_norms:
                    extras.append(f"Escuelas registradas: {', '.join(schools)}")
                if types and "tipo" in col_norms:
                    extras.append(f"Tipos registrados: {', '.join(types)}")
                if extras:
                    line = f"{line} | {' | '.join(extras)}"
            elif cname == "runes":
                col_norms = {_strip_accents(str(col).lower()) for col in raw_cols}
                rune_schools, rune_domains = await self._get_registered_rune_values()
                extras = []
                if rune_schools and "escuela" in col_norms:
                    extras.append(f"Escuelas registradas: {', '.join(rune_schools)}")
                if rune_domains and "dominio" in col_norms:
                    extras.append(f"Dominios registrados: {', '.join(rune_domains)}")
                if extras:
                    line = f"{line} | {' | '.join(extras)}"
            lines.append(line)
        return "\n".join(lines)

    async def _get_registered_spell_values(self) -> tuple[list[str], list[str]]:
        if not hasattr(self.store, "list_distinct_values"):
            return [], []
        schools = await self.store.list_distinct_values(UNIFIED_SPELLS_COLLECTION, "escuela")
        types = await self.store.list_distinct_values(UNIFIED_SPELLS_COLLECTION, "tipo")
        return schools, types

    async def _get_registered_rune_values(self) -> tuple[list[str], list[str]]:
        if not hasattr(self.store, "list_distinct_values"):
            return [], []
        schools = await self.store.list_distinct_values("runes", "escuela")
        domains = await self.store.list_distinct_values("runes", "dominio")
        return schools, domains

    @staticmethod
    def _sanitize_log_arguments(arguments: Any) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            return {}
        safe: dict[str, Any] = {}
        for key in ("collection", "search_text", "filters", "sort_by", "sort_order", "limit"):
            if key in arguments and arguments[key] is not None:
                val = arguments[key]
                if isinstance(val, dict):
                    safe[key] = {str(k)[:40]: str(v)[:80] for k, v in list(val.items())[:5]}
                elif isinstance(val, str):
                    safe[key] = val[:120]
                else:
                    safe[key] = val
        return safe

    @staticmethod
    def _is_pure_attribute_talent_query(query: str) -> bool:
        """Return True for attribute-talent queries that do not explicitly target CSV entities."""
        normalized = _strip_accents((query or "").lower())
        if not normalized:
            return False
        if not re.search(r"\btalentos?\b", normalized):
            return False
        return not re.search(
            r"\b(rasgo|rasgos|hechizo|hechizos|conjuro|conjuros|runa|runas|"
            r"habilidad|habilidades|aptitud|aptitudes|csv|tabla|catalogo|archivo|fila|filas)\b",
            normalized,
        )

    @staticmethod
    def _has_csv_planner_signal(query: str) -> bool:
        """Return True when the query has explicit spell, list, table, or catalog signals."""
        normalized = _strip_accents((query or "").lower())
        if not normalized:
            return False
        if MongoCsvTool._is_pure_attribute_talent_query(query):
            return False
        if is_spell_list_query(query):
            return True
        return bool(
            re.search(
                r"\b("
                r"cuantos|cuantas|total|cantidad|conteo|distribucion|desglose|distintos|unicos|"
                r"hechizo|hechizos|conjuro|conjuros|truco|trucos|sortilegio|sortilegios|"
                r"spell|spells|runa|runas|dominio|habilidad|habilidades|rasgo|rasgos|"
                r"heroica|heroicas|heroicos|tabla|csv|catalogo|archivo|fila|filas|columna|columnas|"
                r"lista|listar|listame|listado|cuales\s+son|todos\s+los|top\s+\d+|"
                r"magia|arcana|arcano|divina|divino|psionica|psionico|druidica|druidico|"
                r"vil|runica|runico|elemental|sangre|sombras|luz|necromancia|nigromancia|"
                r"ranura|ranuras|enfriamiento|cooldown|canalizable|coste|mana|espiritu|"
                r"arma|armas|armadura|armaduras|equipo|objeto|objetos|item|items|"
                r"profesion|profesiones|dote|dotes|raza|razas|linaje|linajes|"
                r"escuela|escuelas|tier|rango|nivel"
                r")\b",
                normalized,
            )
        )

    async def resolve_query_with_status(
        self,
        llm_client: Any,
        query: str,
        *,
        inference_gate: InferenceGate | None = None,
        timeout_seconds: float = 15.0,
    ) -> tuple[list[SearchResult], str | None]:
        """Resolve a CSV query with LLM planning and fail-closed unregistered magic type detection.

        Returns (evidence_items, status) where status is None or 'unregistered_magic_type'.
        """
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return [], None

        catalog_text = await self.build_catalog_summary_text()
        if not catalog_text:
            return [], None

        is_rune_query = bool(re.search(r"\b(runa|runas)\b", _strip_accents(cleaned_query.lower())))
        if is_rune_query:
            rune_schools, rune_domains = await self._get_registered_rune_values()
            if rune_schools or rune_domains:
                req_status, _ = resolve_requested_magic_school(
                    cleaned_query,
                    [*rune_schools, *rune_domains],
                )
                if req_status == "unregistered":
                    logger.bind(
                        event="tool_execution",
                        tool_name="resolve_magic_school",
                        reason="unregistered_magic_type",
                        target_collection="runes",
                    ).info("Requested magic type is not registered in MongoDB runes catalog")
                    return [], "unregistered_magic_type"
        else:
            registered_schools, registered_types = await self._get_registered_spell_values()
            if registered_schools or registered_types:
                req_status, _ = resolve_requested_magic_school(
                    cleaned_query,
                    registered_schools,
                    registered_types,
                )
                if req_status == "unregistered":
                    logger.bind(
                        event="tool_execution",
                        tool_name="resolve_magic_school",
                        reason="unregistered_magic_type",
                    ).info("Requested magic type is not registered in MongoDB spells catalog")
                    return [], "unregistered_magic_type"

        collected_evidence: list[SearchResult] = []
        seen_ids: set[str] = set()
        fallback_used = False
        native_tool_executed = False
        json_fallback_executed = False
        self.last_planner_status: str = "not_run"

        async def _tool_executor(
            name: str,
            arguments: dict[str, Any],
            *,
            tool_call_id: str | None = None,
        ) -> str:
            nonlocal native_tool_executed, json_fallback_executed
            if fallback_used:
                json_fallback_executed = True
            else:
                native_tool_executed = True
            resolved_id = (tool_call_id or "").strip() or uuid.uuid4().hex
            result_json, items = await self.execute(
                name,
                arguments,
                tool_call_id=resolved_id,
                user_query_hint=cleaned_query,
            )
            logger.bind(
                event="tool_execution",
                tool_name=name,
                tool_call_id=resolved_id,
                arguments=self._sanitize_log_arguments(arguments),
                fallback_used=fallback_used,
                rows_returned=len(items),
            ).info("MongoCsvTool executed")
            for item in items:
                if item.chunk_id not in seen_ids:
                    seen_ids.add(item.chunk_id)
                    collected_evidence.append(item)
            return result_json

        if not self._has_csv_planner_signal(cleaned_query):
            fallback_results, fb_status = await self._deterministic_spell_fallback_with_status(
                cleaned_query
            )
            if fb_status == "unregistered_magic_type":
                self.last_planner_status = "unregistered_magic_type"
                return [], "unregistered_magic_type"
            if fallback_results:
                self.last_planner_status = "deterministic_fallback_called"
                return fallback_results, None
            self.last_planner_status = "no_csv_needed"
            logger.bind(
                event="tool_execution",
                tool_name="resolve_query_with_status",
                csv_planner_status="no_csv_needed",
                bypass_reason="no_csv_signal",
                rows_returned=0,
            ).info("MongoCsvTool planner bypassed for non-CSV query")
            return [], None

        user_prompt = f"{catalog_text}\n\n[CONSULTA DEL JUGADOR]\n{cleaned_query}"

        supports_tools_attr = getattr(llm_client, "supports_tools", None)
        has_native_tools = (
            bool(supports_tools_attr)
            if supports_tools_attr is not None
            else callable(getattr(llm_client, "generate_with_tools", None))
        )
        if has_native_tools:
            try:
                async def _run_native() -> str:
                    async with timed_inference_slot(inference_gate):
                        return await call_llm_generate_with_tools(
                            llm_client,
                            CSV_TOOL_PLANNER_SYSTEM_PROMPT,
                            user_prompt,
                            tools=self.get_tool_definitions(),
                            tool_executor=_tool_executor,
                            max_tool_rounds=3,
                            temperature=0.0,
                            think=False,
                            options={"num_predict": 256},
                            should_stop=lambda: bool(collected_evidence),
                        )

                native_response = await asyncio.wait_for(_run_native(), timeout=timeout_seconds)
                if collected_evidence:
                    self.last_planner_status = "tool_called"
                    return collected_evidence, None
                if re.search(r"\bNO_CSV_NEEDED\b", native_response or "", re.IGNORECASE):
                    self.last_planner_status = "no_csv_needed"
                    logger.bind(
                        event="tool_execution",
                        tool_name="resolve_query_with_status",
                        csv_planner_status="no_csv_needed",
                        rows_returned=0,
                    ).info("MongoCsvTool planner explicitly returned NO_CSV_NEEDED; skipping fallbacks")
                    return [], None
                logger.info("Tool calling nativo no devolvió evidencia; intentando fallback JSON.")
            except Exception as exc:  # noqa: BLE001
                self.last_planner_status = "error"
                logger.warning(
                    f"Tool calling nativo falló en MongoCsvTool (usando fallback JSON): {exc}"
                )

        # Fallback: structured JSON tool-call selection via standard generate()
        allow_unanchored_spells = is_spell_list_query(cleaned_query)
        try:
            async def _run_json() -> str:
                async with timed_inference_slot(inference_gate):
                    return await call_llm_generate(
                        llm_client,
                        CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT,
                        user_prompt,
                        temperature=0.0,
                        think=False,
                        options={"num_predict": 256},
                    )

            raw = await asyncio.wait_for(_run_json(), timeout=timeout_seconds)
            tool_calls = self._parse_json_tool_calls(raw)
            fallback_used = True
            for call in tool_calls[:3]:
                call_args = call.get("arguments") or {}
                call_collection = str(call_args.get("collection") or "").strip().lower()
                call_search_text = str(call_args.get("search_text") or "").strip()
                if not allow_unanchored_spells and call_collection in {UNIFIED_SPELLS_COLLECTION, "spells"} and not call_search_text:
                    logger.bind(
                        event="tool_execution",
                        tool_name=call.get("name"),
                        fallback_used=True,
                        reason="blocked_unanchored_spells_fallback",
                        rows_returned=0,
                    ).info("Blocked unanchored spells fallback query without list intent")
                    continue
                await _tool_executor(call["name"], call_args)
            if collected_evidence:
                self.last_planner_status = "json_fallback_called"
        except Exception as exc:  # noqa: BLE001
            self.last_planner_status = "error"
            logger.warning(f"No se pudo planificar consulta CSV en MongoDB: {exc}")

        if not collected_evidence:
            fallback_used = True
            fallback_results, fb_status = await self._deterministic_spell_fallback_with_status(
                cleaned_query
            )
            if fb_status == "unregistered_magic_type":
                self.last_planner_status = "unregistered_magic_type"
                logger.bind(
                    event="tool_execution",
                    tool_name="deterministic_spell_fallback",
                    fallback_used=True,
                    reason="unregistered_magic_type",
                    rows_returned=0,
                ).info("MongoCsvTool executed")
                return [], "unregistered_magic_type"
            for item in fallback_results:
                if item.chunk_id not in seen_ids:
                    seen_ids.add(item.chunk_id)
                    collected_evidence.append(item)
            if collected_evidence:
                self.last_planner_status = "deterministic_fallback_called"
            elif self.last_planner_status == "not_run":
                if json_fallback_executed:
                    self.last_planner_status = "json_fallback_empty"
                elif native_tool_executed:
                    self.last_planner_status = "tool_called_empty"
                else:
                    self.last_planner_status = "no_csv_needed"

        return collected_evidence, None

    async def resolve_query_with_llm(
        self,
        llm_client: Any,
        query: str,
        *,
        inference_gate: InferenceGate | None = None,
        timeout_seconds: float = 15.0,
    ) -> list[SearchResult]:
        """Let the LLM decide whether to invoke the MongoDB CSV tool and return verified SearchResults."""
        items, _ = await self.resolve_query_with_status(
            llm_client,
            query,
            inference_gate=inference_gate,
            timeout_seconds=timeout_seconds,
        )
        return items

    async def _deterministic_spell_fallback(self, query: str) -> list[SearchResult]:
        """Direct MongoDB 'spells' lookup when LLM tool calling and JSON fallback yield no evidence."""
        items, _ = await self._deterministic_spell_fallback_with_status(query)
        return items

    async def _deterministic_spell_fallback_with_status(
        self,
        query: str,
    ) -> tuple[list[SearchResult], str | None]:
        """Direct MongoDB 'spells' lookup returning (results, status) with fail-closed school check."""
        spells_meta = await self.store.resolve_collection_metadata(UNIFIED_SPELLS_COLLECTION)
        if spells_meta is None:
            return [], None

        norm_q = _strip_accents(query.lower())
        columns = list(spells_meta.get("columns") or [])
        has_spell_word = bool(
            re.search(
                r"\b(hechizo|hechizos|spell|spells|conjuro|conjuros|truco|trucos|sortilegio|sortilegios)\b",
                norm_q,
            )
        )

        explicit_listing = bool(_LISTING_HINT_RE.search(norm_q) or is_spell_list_query(query))
        analytical_query = is_analytical_or_rules_query(query)
        if has_spell_word and (
            explicit_listing
            or (_RANKING_HINT_RE.search(norm_q) and not analytical_query)
        ):
            registered_schools, registered_types = await self._get_registered_spell_values()
            school_status, school_filter = resolve_requested_magic_school(
                query,
                registered_schools,
                registered_types,
            )
            if school_status == "unregistered":
                return [], "unregistered_magic_type"

            requested_limit = extract_spell_list_limit(query) or self.max_rows_per_query
            limit = max(1, min(requested_limit, self.max_rows_per_query))
            power_cols = pick_power_sort_columns(columns)
            sort_by = ",".join(power_cols[:2]) if power_cols else None
            _, rows = await self.store.query_collection(
                UNIFIED_SPELLS_COLLECTION,
                filters=school_filter,
                sort_by=sort_by,
                sort_order="desc",
                limit=limit,
            )
            return [build_csv_row_search_result(meta=spells_meta, row=r, score=0.55) for r in rows], None

        # Entity name lookup against 'Nombre' column only (avoids false positives on rules questions)
        name_col = next((c for c in columns if c.lower() == "nombre"), None)
        if not name_col:
            return [], None

        # 1. Quoted entity lookup (e.g. "Resume 'Eco de Serenidad' para mesa.")
        quoted_matches = re.findall(r"['\"“”‘’]([^'\"“”‘’]{3,80})['\"“”‘’]", query)
        for quoted in quoted_matches:
            candidate = quoted.strip()
            if len(candidate) >= 3:
                _, quoted_rows = await self.store.query_collection(
                    UNIFIED_SPELLS_COLLECTION,
                    filters={name_col: candidate},
                    limit=5,
                )
                if quoted_rows:
                    return [build_csv_row_search_result(meta=spells_meta, row=r, score=0.9) for r in quoted_rows], None

        question_noise = {
            "cuanto", "cuanta", "cuesta", "coste", "mana", "espiritu", "cordura",
            "efecto", "hace", "como", "funciona", "cual", "cuales", "que", "sobre",
            "dime", "explica", "explicame", "tiene", "puede", "puedo", "usa", "usar",
            "resume", "resumen", "resumir", "resumeme", "muestra", "muestrame", "mesa",
            "hechizo", "hechizos", "spell", "spells", "conjuro", "conjuros",
            "es", "son", "para", "por", "con", "en",
        }
        tokens = re.findall(r"[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ0-9]+", query)
        content_tokens = [
            tok for tok in tokens
            if _strip_accents(tok.lower()) not in question_noise
        ]
        # Build candidate phrases by trimming leading/trailing connector stopwords
        trimmed = list(content_tokens)
        connectors = {"de", "del", "la", "las", "el", "los", "un", "una", "y", "o"}
        while trimmed and _strip_accents(trimmed[0].lower()) in connectors:
            trimmed.pop(0)
        while trimmed and _strip_accents(trimmed[-1].lower()) in connectors:
            trimmed.pop()

        if len(trimmed) >= 1:
            phrase = " ".join(trimmed)
            if len(phrase) >= 4:
                _, exact_rows = await self.store.query_collection(
                    UNIFIED_SPELLS_COLLECTION,
                    filters={name_col: phrase},
                    limit=5,
                )
                if exact_rows:
                    return [build_csv_row_search_result(meta=spells_meta, row=r, score=0.85) for r in exact_rows], None

        # Token-level fallback on 'Nombre' only when the query expresses explicit spell lookup intent
        # and is not an analytical, comparative, or general mechanics question.
        if not has_spell_word or is_analytical_or_rules_query(query):
            return [], None

        distinctive = [
            tok for tok in trimmed
            if len(tok) >= 4 and _strip_accents(tok.lower()) not in _SEARCH_STOPWORDS
        ]
        for tok in distinctive:
            _, tok_rows = await self.store.query_collection(
                UNIFIED_SPELLS_COLLECTION,
                filters={name_col: tok},
                limit=5,
            )
            if tok_rows:
                return [build_csv_row_search_result(meta=spells_meta, row=r, score=0.6) for r in tok_rows], None

        return [], None

    @staticmethod
    def _parse_json_tool_calls(raw_output: str) -> list[dict[str, Any]]:
        if not isinstance(raw_output, str) or not raw_output.strip():
            return []
        match = _JSON_BLOCK_RE.search(raw_output.strip())
        if not match:
            return []
        try:
            data = json.loads(match.group(0))
        except ValueError:
            return []
        if not isinstance(data, dict):
            return []
        raw_calls = data.get("tool_calls")
        if not isinstance(raw_calls, list):
            return []
        parsed: list[dict[str, Any]] = []
        for item in raw_calls:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            args = item.get("arguments")
            if isinstance(name, str) and name.strip():
                parsed.append(
                    {
                        "name": name.strip(),
                        "arguments": args if isinstance(args, dict) else {},
                    }
                )
        return parsed
