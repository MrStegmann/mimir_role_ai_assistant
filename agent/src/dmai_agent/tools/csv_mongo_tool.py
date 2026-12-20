"""LLM tool for querying structured CSV collections stored in MongoDB without Qdrant."""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from typing import Any

from loguru import logger

from dmai_agent.concurrency.inference_gate import InferenceGate, timed_inference_slot
from dmai_agent.graph.spell_formatter import is_analytical_or_rules_query
from dmai_agent.llm.ollama_client import call_llm_generate, call_llm_generate_with_tools
from dmai_agent.observability.query_log import build_harness_event
from dmai_agent.persistence.csv_catalog_store import (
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

CSV_TOOL_PLANNER_SYSTEM_PROMPT = """Eres un asistente encargado de consultar datos exactos de las tablas CSV almacenadas en MongoDB (hechizos en la colección unificada `spells`, runas, habilidades, rasgos positivos/negativos, aptitudes heroicas, etc.).

REGLAS IMPORTANTES:
1. Si la pregunta menciona un hechizo, runa, habilidad, rasgo o aptitud concreta, o pide LISTAR, FILTRAR o COMPARAR elementos de una tabla CSV (por ejemplo "los 10 hechizos arcanos más poderosos"), DEBES llamar a `query_csv_collection`.
2. Todos los hechizos de todas las escuelas (Magia Arcana, Sombras, Elune, Chi, Elemental, Luz Sagrada, Naturaleza, Nigromancia) están en la colección unificada `spells` (con columna `Escuela`).
3. Para LISTAR o pedir los MÁS PODEROSOS/MEJORES de `spells` (o de una escuela concreta):
   - NO pongas texto genérico ni el nombre de la colección en `search_text` (NUNCA pongas `"Tipo: arcano"` ni `"hechizos arcanos"` en `search_text`).
   - Deja `search_text` vacío/omitido, usa `filters` si se pide una escuela (ej. `{"Escuela": "Magia Arcana"}`) y usa `sort_by` (por ejemplo `"Tipo de hechizo,Maná"` o `"Maná"`) con `sort_order: "desc"` y `limit: 10`.
4. Usa `search_text` SOLO para buscar un nombre o palabra clave concreta que aparezca dentro de las celdas (por ejemplo `"Bola de fuego"` o `"Cojera"`). Si una pregunta analítica o comparativa menciona un hechizo concreto por nombre dentro de una escuela (por ejemplo "¿qué distingue a Imposición de Manos en Luz Sagrada?"), busca ese nombre exacto con `search_text` en lugar de volcar 10 filas de toda la escuela.
5. Si la pregunta es sobre cómo funciona una mecánica general de clase, recurso o regla narrativa del manual (por ejemplo: iniciativa, combate general, creación de ficha, Cordura, Abrazar las Sombras, Descanso o Umbrales), NO llames a ninguna herramienta sobre `spells` ni otros catálogos y responde `"NO_CSV_NEEDED"` (salvo que el jugador pida explícitamente listar hechizos o consultar un hechizo concreto por nombre)."""

CSV_TOOL_JSON_FALLBACK_SYSTEM_PROMPT = """Eres un selector de herramienta MongoDB para tablas CSV de un manual de rol.
Devuelve EXCLUSIVAMENTE un objeto JSON válido con la forma:
{"tool_calls": [{"name": "query_csv_collection", "arguments": {"collection": "...", "search_text": "...", "filters": {}, "sort_by": "...", "sort_order": "desc", "limit": 10}}]}
Si la consulta NO requiere consultar ninguna tabla CSV de MongoDB, devuelve exactamente:
{"tool_calls": []}
Reglas:
1. Usa `collection: "spells"` para cualquier consulta sobre hechizos, o el nombre exacto de otra colección disponible, o `"*"` para buscar en todas las colecciones CSV.
2. Si el jugador pide LISTAR o los MÁS PODEROSOS de `spells` (ej. hechizos arcanos), omite `search_text`, opcionalmente filtra por `{"Escuela": "Magia Arcana"}` y usa `sort_by` (ej. `"Tipo de hechizo,Maná"`) y `sort_order: "desc"`.
3. Usa `search_text` solo con el nombre concreto a buscar (sin prefijos como `"Tipo:"`).
4. No devuelvas texto fuera del JSON."""

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)
_RANKING_HINT_RE = re.compile(
    r"\b(poderos\w*|fuert\w*|mejor\w*|mayor\w*|alto\w*|altas|top|caro\w*|costos\w*|cataclismo|potente\w*|dano|daño|maximo|maxima)\b",
    re.IGNORECASE,
)
_LISTING_HINT_RE = re.compile(
    r"\b(lista|listar|listado|muestra|muestrame|dame\s+los|cuales\s+son|todos\s+los)\b",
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
        "dame", "muestra", "muestrame", "cuales", "son", "top", "arcano", "arcanos",
        "arcana", "arcanas", "sombra", "sombras", "naturaleza", "elemental",
        "elementales", "nigromancia", "elune", "chi", "luz", "sagrada",
        "ocurre", "pasa", "sucede", "tiempo", "reutilizacion", "defensivo",
        "defensiva", "defensa", "emplea", "tirada", "falla", "fallo",
        "caracteristica", "distingue", "diferencia", "respecto", "convencional",
    }
)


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
                        "Consulta filas exactas de una colección CSV en MongoDB (hechizos, runas, rasgos, "
                        "habilidades, aptitudes heroicas, etc.) evitando alucinaciones. "
                        "Usa collection='*' si no estás seguro de qué colección contiene el dato."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "collection": {
                                "type": "string",
                                "description": (
                                    "Nombre de la colección MongoDB (ej. 'spells', 'rasgos_positivos') "
                                    "o '*' para buscar en todas las colecciones CSV."
                                ),
                            },
                            "search_text": {
                                "type": "string",
                                "description": (
                                    "Texto o nombre a buscar en cualquier columna (insensible a mayúsculas y tildes), "
                                    "por ejemplo 'Bola de fuego' o 'Cojera'."
                                ),
                            },
                            "filters": {
                                "type": "object",
                                "description": (
                                    "Filtros opcionales exactos/parciales por columna: "
                                    "diccionario {nombre_columna: valor_a_buscar}."
                                ),
                                "additionalProperties": {"type": "string"},
                            },
                            "sort_by": {
                                "type": "string",
                                "description": (
                                    "Columna(s) opcionales para ordenar resultados (separadas por coma), "
                                    "ej. 'Tipo de hechizo,Maná' o 'Maná'. Soporta orden numérico y por rango."
                                ),
                            },
                            "sort_order": {
                                "type": "string",
                                "enum": ["desc", "asc"],
                                "description": "Dirección de ordenación: 'desc' (mayor a menor, por defecto) o 'asc'.",
                            },
                            "limit": {
                                "type": "integer",
                                "description": "Número máximo de filas a devolver (por defecto 15, máximo 50).",
                            },
                        },
                        "required": [],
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
                    "row_count": c.get("row_count", 0),
                    "columns": c.get("columns", []),
                    "sample_entries": c.get("sample_entries", [])[:5],
                }
                for c in collections
            ]
            return json.dumps({"collections": summary}, ensure_ascii=False), []

        if tool_name == "query_csv_collection":
            collection = str(args.get("collection") or "*").strip() or "*"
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
                    logger.bind(**evt).warning("MongoCsvTool dropped disallowed reserved filter keys")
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
                if search_text and not filters and not sort_by:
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
                        _, matched_rows = await self.store.query_collection(
                            str(col_meta["collection_name"]),
                            search_text=search_text,
                            filters=filters,
                            sort_by=sort_by,
                            sort_order=sort_order,
                            limit=limit - total_found,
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

            meta = await self.store.resolve_collection_metadata(collection)
            if meta is None:
                available = [c.get("collection_name") for c in await self.store.list_collections()]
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

            if filters:
                allowed_filters, rejected_cols = self.store.validate_filter_columns(
                    list(meta.get("columns") or []),
                    filters,
                )
                if rejected_cols:
                    evt = build_harness_event(
                        event="tool_execution",
                        failure_type="security",
                        layer="tool_guard",
                        reason="disallowed_filter_column",
                        tool_call_id=resolved_call_id,
                        tool_name=tool_name,
                        rejected_keys=rejected_cols,
                    )
                    logger.bind(**evt).warning("MongoCsvTool rejected unknown/disallowed filter columns")
                filters = allowed_filters or None

            meta, rows = await self.store.query_collection(
                collection,
                search_text=search_text,
                filters=filters,
                sort_by=sort_by,
                sort_order=sort_order,
                limit=limit,
            )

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

    async def build_catalog_summary_text(self) -> str:
        """Build a concise summary of available MongoDB CSV collections for the LLM tool prompt."""
        collections = await self.store.list_collections()
        if not collections:
            return ""
        lines = ["[COLECCIONES CSV DISPONIBLES EN MONGODB]"]
        for c in collections:
            cname = c.get("collection_name", "")
            cols = ", ".join(c.get("columns") or [])
            count = c.get("row_count", 0)
            lines.append(f"- {cname} ({count} filas) | Columnas: {cols}")
        return "\n".join(lines)

    async def resolve_query_with_llm(
        self,
        llm_client: Any,
        query: str,
        *,
        inference_gate: InferenceGate | None = None,
        timeout_seconds: float = 15.0,
    ) -> list[SearchResult]:
        """Let the LLM decide whether to invoke the MongoDB CSV tool and return verified SearchResults."""
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return []

        catalog_text = await self.build_catalog_summary_text()
        if not catalog_text:
            return []

        collected_evidence: list[SearchResult] = []
        seen_ids: set[str] = set()

        async def _tool_executor(
            name: str,
            arguments: dict[str, Any],
            *,
            tool_call_id: str | None = None,
        ) -> str:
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
                rows_returned=len(items),
            ).info("MongoCsvTool executed")
            for item in items:
                if item.chunk_id not in seen_ids:
                    seen_ids.add(item.chunk_id)
                    collected_evidence.append(item)
            return result_json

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

                await asyncio.wait_for(_run_native(), timeout=timeout_seconds)
                if collected_evidence:
                    return collected_evidence
                logger.info("Tool calling nativo no devolvió evidencia; intentando fallback JSON.")
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    f"Tool calling nativo falló en MongoCsvTool (usando fallback JSON): {exc}"
                )

        # Fallback: structured JSON tool-call selection via standard generate()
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
            for call in tool_calls[:3]:
                await _tool_executor(call["name"], call["arguments"])
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"No se pudo planificar consulta CSV en MongoDB: {exc}")

        if not collected_evidence:
            fallback_results = await self._deterministic_spell_fallback(cleaned_query)
            for item in fallback_results:
                if item.chunk_id not in seen_ids:
                    seen_ids.add(item.chunk_id)
                    collected_evidence.append(item)

        return collected_evidence

    async def _deterministic_spell_fallback(self, query: str) -> list[SearchResult]:
        """Direct MongoDB 'spells' lookup when LLM tool calling and JSON fallback yield no evidence."""
        spells_meta = await self.store.resolve_collection_metadata(UNIFIED_SPELLS_COLLECTION)
        if spells_meta is None:
            return []

        norm_q = _strip_accents(query.lower())
        columns = list(spells_meta.get("columns") or [])
        has_spell_word = bool(
            re.search(
                r"\b(hechizo|hechizos|spell|spells|conjuro|conjuros|truco|trucos|sortilegio|sortilegios)\b",
                norm_q,
            )
        )

        if has_spell_word and (_LISTING_HINT_RE.search(norm_q) or _RANKING_HINT_RE.search(norm_q)):
            school_map = {
                "arcano": "Magia Arcana",
                "arcanos": "Magia Arcana",
                "sombra": "Sombras",
                "sombras": "Sombras",
                "elune": "Elune",
                "chi": "Chi",
                "elemental": "Elemental",
                "elementales": "Elemental",
                "luz": "Luz Sagrada",
                "sagrada": "Luz Sagrada",
                "naturaleza": "Naturaleza",
                "nigromancia": "Nigromancia",
            }
            school_filter: dict[str, str] | None = None
            for kw, label in school_map.items():
                if re.search(rf"\b{kw}\b", norm_q):
                    school_filter = {"Escuela": label}
                    break
            power_cols = pick_power_sort_columns(columns)
            sort_by = ",".join(power_cols[:2]) if power_cols else None
            _, rows = await self.store.query_collection(
                UNIFIED_SPELLS_COLLECTION,
                filters=school_filter,
                sort_by=sort_by,
                sort_order="desc",
                limit=self.max_rows_per_query,
            )
            return [build_csv_row_search_result(meta=spells_meta, row=r, score=0.55) for r in rows]

        # Entity name lookup against 'Nombre' column only (avoids false positives on rules questions)
        name_col = next((c for c in columns if c.lower() == "nombre"), None)
        if not name_col:
            return []

        question_noise = {
            "cuanto", "cuanta", "cuesta", "coste", "mana", "espiritu", "cordura",
            "efecto", "hace", "como", "funciona", "cual", "cuales", "que", "sobre",
            "dime", "explica", "explicame", "tiene", "puede", "puedo", "usa", "usar",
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
                    return [build_csv_row_search_result(meta=spells_meta, row=r, score=0.85) for r in exact_rows]

        # Token-level fallback on 'Nombre' only when the query expresses explicit spell lookup intent
        # and is not an analytical, comparative, or general mechanics question.
        if not has_spell_word or is_analytical_or_rules_query(query):
            return []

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
                return [build_csv_row_search_result(meta=spells_meta, row=r, score=0.6) for r in tok_rows]

        return []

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
