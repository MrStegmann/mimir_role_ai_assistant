"""Filtered hybrid rules search tool backed by HybridRetriever (FR-001..FR-004)."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Literal

from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from dmai_agent.rag.schemas import (
    DOC_ID_PATTERN,
    VALID_CATEGORIAS,
    VALID_TIPOS,
    CategoriaDominio,
    SearchFilter,
    SearchResult,
    TipoContenido,
)

FilterSource = Literal["explicit", "inferred"]

_INVALID_FILTER_MESSAGE = (
    "El filtro indicado no es válido. Usa valores permitidos para tipo, categoría o doc_id."
)
_SERVICE_UNAVAILABLE_MESSAGE = (
    "El servicio de búsqueda del manual no está disponible en este momento. "
    "No se puede determinar si existen reglas coincidentes."
)
_BROADENED_FALLBACK_MESSAGE = (
    "No hubo coincidencias exactas con el filtro inferido; "
    "se amplió la búsqueda una vez sin filtros para ofrecer resultados relacionados."
)


class RulesSearchRequest(BaseModel):
    """Strict request schema for search_rules_manual."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., description="Consulta de búsqueda sobre reglas del manual.")
    tipo: TipoContenido | None = Field(default=None, description="Tipo de contenido permitido.")
    categoria: CategoriaDominio | None = Field(
        default=None, description="Categoría temática permitida."
    )
    doc_id: str | None = Field(default=None, description="Identificador normalizado [a-z0-9_]+.")
    top_k: int = Field(default=5, ge=1, le=20, description="Máximo de resultados (1..20).")
    filter_source: FilterSource = Field(
        default="explicit",
        description="Origen del filtro: 'explicit' no se relaja; 'inferred' reintenta una vez sin filtros.",
    )

    @field_validator("query", mode="before")
    @classmethod
    def _validate_query(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("query debe ser una cadena de texto.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query no puede estar vacía.")
        return cleaned

    @field_validator("tipo", "categoria", mode="before")
    @classmethod
    def _empty_optional_to_none(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("doc_id", mode="before")
    @classmethod
    def _validate_doc_id(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("doc_id debe ser una cadena de texto.")
        cleaned = value.strip()
        if not cleaned:
            return None
        if not DOC_ID_PATTERN.match(cleaned):
            raise ValueError(f"doc_id '{cleaned}' debe cumplir el patrón [a-z0-9_]+.")
        return cleaned


class RulesSearchResponse(BaseModel):
    """Structured response schema for search_rules_manual."""

    model_config = ConfigDict(extra="forbid")

    query: str
    applied_filters: dict[str, str] = Field(default_factory=dict)
    filter_source: FilterSource = "explicit"
    broadened_fallback: bool = False
    results: list[SearchResult] = Field(default_factory=list)
    total_returned: int = Field(default=0, ge=0)
    error: str | None = None
    message: str | None = None


_COMBAT_INTERRUPT_RE = re.compile(
    r"\b(?:interrump\w*|interrupci[oó]n|silenci\w*|lanzamiento\s+prolongado|"
    r"antes\s+de\s+completar\w*|me\s+golpean|pierdo\s+el\s+recurso|"
    r"activ\w+\s+el\s+cd|canalizaci[oó]n)\b",
    re.IGNORECASE,
)
_CREATION_INTENT_RE = re.compile(
    r"\b(?:crear\s+un\s+hechizo|dise[ñn]ar|balance\s+de\s+hechizos|auditor[ií]a|checklist|ipb)\b",
    re.IGNORECASE,
)
_NORMATIVE_RULE_RE = re.compile(
    r"\b(?:matriz|vulnerabilidad(?:\s+r[uú]nica)?|regla\s+general|reglas\s+generales|"
    r"ataque\s+de\s+oportunidad|\bado\b|desplazamiento\s+forzado|iniciativa|turno)\b",
    re.IGNORECASE,
)
_EXAMPLE_INTENT_RE = re.compile(r"\bejemplo|ejemplos|ilustraci[oó]n\b", re.IGNORECASE)


def infer_rules_filter(query: str) -> SearchFilter | None:
    """Deterministically infer a safe SearchFilter for unambiguous normative rule queries.

    Returns None when the query is broad, asks for examples, or targets creation workflows.
    """
    cleaned = (query or "").strip()
    if not cleaned or _EXAMPLE_INTENT_RE.search(cleaned):
        return None
    if _COMBAT_INTERRUPT_RE.search(cleaned) and not _CREATION_INTENT_RE.search(cleaned):
        return SearchFilter(tipo="regla")
    if _NORMATIVE_RULE_RE.search(cleaned) and not _CREATION_INTENT_RE.search(cleaned):
        return SearchFilter(tipo="regla")
    return None


def _build_applied_filters_dict(search_filter: SearchFilter | None) -> dict[str, str]:
    if search_filter is None:
        return {}
    applied: dict[str, str] = {}
    if search_filter.tipo:
        applied["tipo"] = search_filter.tipo
    if search_filter.categoria:
        applied["categoria"] = search_filter.categoria
    if search_filter.doc_id:
        applied["doc_id"] = search_filter.doc_id
    return applied


class RulesSearchTool:
    """Executes validated filtered hybrid search against HybridRetriever with controlled fallback."""

    def __init__(
        self,
        retriever: Any,
        *,
        timeout_seconds: float = 15.0,
        score_threshold: float | None = None,
    ) -> None:
        self.retriever = retriever
        self.timeout_seconds = float(timeout_seconds)
        self.score_threshold = score_threshold

    @staticmethod
    def get_tool_definitions() -> list[dict[str, Any]]:
        """Return OpenAI/Ollama-compatible tool schema for search_rules_manual."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "search_rules_manual",
                    "description": (
                        "Busca reglas del manual en Qdrant aplicando filtros opcionales de tipo "
                        "de contenido, categoría temática o doc_id para evitar colisiones entre "
                        "ejemplos y reglas normativas."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Consulta de búsqueda sobre reglas del manual.",
                            },
                            "tipo": {
                                "type": "string",
                                "description": (
                                    f"Tipo permitido: {', '.join(VALID_TIPOS)}."
                                ),
                            },
                            "categoria": {
                                "type": "string",
                                "description": (
                                    "Categoría permitida del vocabulario controlado "
                                    "(ej. combate, magia_arcana, reglas_sistema)."
                                ),
                            },
                            "doc_id": {
                                "type": "string",
                                "description": "Identificador normalizado de documento [a-z0-9_]+.",
                            },
                            "top_k": {
                                "type": "integer",
                                "description": "Máximo de resultados (1..20, por defecto 5).",
                            },
                        },
                        "required": ["query"],
                    },
                },
            }
        ]

    async def _call_retriever(
        self,
        *,
        query: str,
        search_filter: SearchFilter | None,
        limit: int,
        score_threshold: float | None,
    ) -> list[SearchResult]:
        kwargs: dict[str, Any] = {
            "query": query,
            "filters": search_filter,
            "limit": limit,
        }
        if score_threshold is not None:
            kwargs["score_threshold"] = score_threshold
        raw = await asyncio.wait_for(
            asyncio.to_thread(self.retriever.search, **kwargs),
            timeout=self.timeout_seconds,
        )
        return list(raw or [])

    async def search(
        self,
        request: RulesSearchRequest | dict[str, Any],
        *,
        score_threshold: float | None = None,
    ) -> RulesSearchResponse:
        """Validate request, query HybridRetriever, and apply single inferred fallback retry."""
        raw_query = ""
        raw_source: FilterSource = "explicit"
        if isinstance(request, dict):
            raw_query = str(request.get("query") or "").strip()
            if request.get("filter_source") in ("explicit", "inferred"):
                raw_source = request["filter_source"]
        elif isinstance(request, RulesSearchRequest):
            raw_query = request.query
            raw_source = request.filter_source

        try:
            validated = (
                request
                if isinstance(request, RulesSearchRequest)
                else RulesSearchRequest.model_validate(request)
            )
        except ValidationError as exc:
            logger.bind(
                event="rules_search_tool",
                error="invalid_filter",
                filter_source=raw_source,
            ).warning(f"search_rules_manual rejected invalid request: {exc}")
            return RulesSearchResponse(
                query=raw_query,
                applied_filters={},
                filter_source=raw_source,
                broadened_fallback=False,
                results=[],
                total_returned=0,
                error="invalid_filter",
                message=(
                    f"{_INVALID_FILTER_MESSAGE} "
                    f"Tipos válidos: {', '.join(VALID_TIPOS)}. "
                    f"Categorías válidas: {', '.join(VALID_CATEGORIAS)}."
                ),
            )

        search_filter: SearchFilter | None = None
        if validated.tipo or validated.categoria or validated.doc_id:
            search_filter = SearchFilter(
                tipo=validated.tipo,
                categoria=validated.categoria,
                doc_id=validated.doc_id,
            )
        applied_filters = _build_applied_filters_dict(search_filter)
        effective_threshold = (
            score_threshold if score_threshold is not None else self.score_threshold
        )

        try:
            results = await self._call_retriever(
                query=validated.query,
                search_filter=search_filter,
                limit=validated.top_k,
                score_threshold=effective_threshold,
            )
        except asyncio.TimeoutError:
            logger.bind(
                event="rules_search_tool",
                error="service_unavailable",
                reason="timeout",
            ).warning("search_rules_manual timed out querying retriever")
            return RulesSearchResponse(
                query=validated.query,
                applied_filters=applied_filters,
                filter_source=validated.filter_source,
                broadened_fallback=False,
                results=[],
                total_returned=0,
                error="service_unavailable",
                message=_SERVICE_UNAVAILABLE_MESSAGE,
            )
        except Exception as exc:  # noqa: BLE001 - controlled error boundary
            logger.bind(
                event="rules_search_tool",
                error="service_unavailable",
                reason=type(exc).__name__,
            ).warning(f"search_rules_manual failed querying retriever: {exc}")
            return RulesSearchResponse(
                query=validated.query,
                applied_filters=applied_filters,
                filter_source=validated.filter_source,
                broadened_fallback=False,
                results=[],
                total_returned=0,
                error="service_unavailable",
                message=_SERVICE_UNAVAILABLE_MESSAGE,
            )

        broadened_fallback = False
        message: str | None = None
        final_filters = applied_filters

        if (
            not results
            and search_filter is not None
            and validated.filter_source == "inferred"
        ):
            try:
                results = await self._call_retriever(
                    query=validated.query,
                    search_filter=None,
                    limit=validated.top_k,
                    score_threshold=effective_threshold,
                )
            except Exception as exc:  # noqa: BLE001 - controlled error boundary
                logger.bind(
                    event="rules_search_tool",
                    error="service_unavailable",
                    reason=type(exc).__name__,
                    retry=True,
                ).warning(f"search_rules_manual fallback retry failed: {exc}")
                return RulesSearchResponse(
                    query=validated.query,
                    applied_filters={},
                    filter_source=validated.filter_source,
                    broadened_fallback=True,
                    results=[],
                    total_returned=0,
                    error="service_unavailable",
                    message=_SERVICE_UNAVAILABLE_MESSAGE,
                )
            broadened_fallback = True
            final_filters = {}
            message = _BROADENED_FALLBACK_MESSAGE

        return RulesSearchResponse(
            query=validated.query,
            applied_filters=final_filters,
            filter_source=validated.filter_source,
            broadened_fallback=broadened_fallback,
            results=results,
            total_returned=len(results),
            error=None,
            message=message,
        )

    async def execute(self, arguments: Any = None) -> str:
        """Execute search_rules_manual from LLM tool arguments and return JSON text."""
        if not isinstance(arguments, dict):
            resp = RulesSearchResponse(
                query="",
                applied_filters={},
                filter_source="explicit",
                broadened_fallback=False,
                results=[],
                total_returned=0,
                error="invalid_filter",
                message=_INVALID_FILTER_MESSAGE,
            )
            return json.dumps(resp.model_dump(mode="json"), ensure_ascii=False)
        resp = await self.search(arguments)
        return json.dumps(resp.model_dump(mode="json"), ensure_ascii=False)


__all__ = [
    "RulesSearchRequest",
    "RulesSearchResponse",
    "RulesSearchTool",
    "infer_rules_filter",
]
