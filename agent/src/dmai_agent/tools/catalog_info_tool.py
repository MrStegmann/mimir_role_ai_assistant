"""Deterministic public catalog tool backed by DocumentRegistry (FR-005..FR-007)."""

from __future__ import annotations

import json
from typing import Any, Literal

from loguru import logger
from pydantic import BaseModel, ConfigDict, Field

from dmai_agent.rag.metadata import VERSION_RE

_UNSPECIFIED_VERSION = "no especificada"
_SERVICE_UNAVAILABLE_MESSAGE = (
    "El catálogo de fuentes del manual no está disponible en este momento. "
    "Inténtalo de nuevo en unos instantes."
)


class ManualSourceEntry(BaseModel):
    """Confidentiality-safe public projection of a registered manual document."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    file_type: Literal["md", "txt", "csv"]
    status: Literal["indexed", "error"]
    chunk_count: int = Field(..., ge=0)
    version: str


class ManualCatalogResponse(BaseModel):
    """Grouped public inventory of manual documents and tabular catalogs."""

    model_config = ConfigDict(extra="forbid")

    narrative_documents: list[ManualSourceEntry] = Field(default_factory=list)
    tabular_catalogs: list[ManualSourceEntry] = Field(default_factory=list)
    total_sources: int = Field(default=0, ge=0)
    error: str | None = None
    message: str | None = None


def extract_public_version(doc_id: str, filename: str = "") -> str:
    """Extract explicit version 'vX.Y' using VERSION_RE, or 'no especificada'."""
    for candidate in (filename, doc_id):
        if not candidate:
            continue
        match = VERSION_RE.search(candidate)
        if match:
            return f"v{match.group(1)}.{match.group(2)}"
    return _UNSPECIFIED_VERSION


def format_manual_catalog_markdown(response: ManualCatalogResponse) -> str:
    """Render deterministic Spanish Markdown grouped by narrative vs tabular sources."""
    if response.error:
        return response.message or _SERVICE_UNAVAILABLE_MESSAGE

    if response.total_sources == 0:
        return "Actualmente no hay fuentes registradas en el catálogo del manual."

    lines: list[str] = [
        f"Fuentes disponibles en el manual ({response.total_sources} en total):"
    ]

    lines.append("")
    lines.append("**Documentos narrativos del manual**")
    if response.narrative_documents:
        for entry in response.narrative_documents:
            status_note = "indexado" if entry.status == "indexed" else "error"
            lines.append(
                f"- `{entry.doc_id}` ({entry.file_type}) — versión: {entry.version}, "
                f"estado: {status_note}, fragmentos: {entry.chunk_count}"
            )
    else:
        lines.append("- Ninguno registrado.")

    lines.append("")
    lines.append("**Catálogos tabulares**")
    if response.tabular_catalogs:
        for entry in response.tabular_catalogs:
            status_note = "indexado" if entry.status == "indexed" else "error"
            lines.append(
                f"- `{entry.doc_id}` ({entry.file_type}) — versión: {entry.version}, "
                f"estado: {status_note}, registros: {entry.chunk_count}"
            )
    else:
        lines.append("- Ninguno registrado.")

    return "\n".join(lines)


class CatalogInfoTool:
    """Deterministic, LLM-free tool listing public manual sources from MongoDB."""

    def __init__(self, registry: Any) -> None:
        self.registry = registry

    @staticmethod
    def get_tool_definitions() -> list[dict[str, Any]]:
        """Return OpenAI/Ollama-compatible tool schema for list_manual_sources."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "list_manual_sources",
                    "description": (
                        "Devuelve el catálogo público determinista de documentos narrativos del "
                        "manual y catálogos tabulares registrados, agrupados por tipo, sin "
                        "exponer rutas internas."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": [],
                    },
                },
            }
        ]

    async def list_sources(self) -> ManualCatalogResponse:
        """Read DocumentRegistry.list_records() and return strictly projected grouped catalog."""
        if self.registry is None or not hasattr(self.registry, "list_records"):
            return ManualCatalogResponse(
                error="service_unavailable",
                message=_SERVICE_UNAVAILABLE_MESSAGE,
            )

        try:
            records = await self.registry.list_records()
        except Exception as exc:  # noqa: BLE001 - controlled service error
            logger.bind(
                event="catalog_info_tool",
                error="service_unavailable",
                reason=type(exc).__name__,
            ).warning(f"list_manual_sources failed reading DocumentRegistry: {exc}")
            return ManualCatalogResponse(
                error="service_unavailable",
                message=_SERVICE_UNAVAILABLE_MESSAGE,
            )

        narrative: list[ManualSourceEntry] = []
        tabular: list[ManualSourceEntry] = []

        for rec in records or []:
            doc_id = str(getattr(rec, "doc_id", "")).strip()
            file_type = str(getattr(rec, "file_type", "")).strip().lower()
            status = str(getattr(rec, "status", "error")).strip().lower()
            raw_count = int(getattr(rec, "chunk_count", 0) or 0)
            filename = str(getattr(rec, "filename", "") or "")
            if not doc_id or file_type not in ("md", "txt", "csv"):
                continue
            safe_status: Literal["indexed", "error"] = (
                "indexed" if status == "indexed" else "error"
            )
            entry = ManualSourceEntry(
                doc_id=doc_id,
                file_type=file_type,  # type: ignore[arg-type]
                status=safe_status,
                chunk_count=max(0, raw_count),
                version=extract_public_version(doc_id, filename),
            )
            if file_type == "csv":
                tabular.append(entry)
            else:
                narrative.append(entry)

        narrative.sort(key=lambda e: e.doc_id)
        tabular.sort(key=lambda e: e.doc_id)

        return ManualCatalogResponse(
            narrative_documents=narrative,
            tabular_catalogs=tabular,
            total_sources=len(narrative) + len(tabular),
            error=None,
            message=None,
        )

    async def render_markdown(self) -> tuple[ManualCatalogResponse, str]:
        """Convenience helper returning (ManualCatalogResponse, formatted_spanish_markdown)."""
        resp = await self.list_sources()
        return resp, format_manual_catalog_markdown(resp)

    async def execute(self, arguments: Any = None) -> str:
        """Execute list_manual_sources and return confidentiality-safe JSON string."""
        _ = arguments
        resp = await self.list_sources()
        return json.dumps(resp.model_dump(mode="json"), ensure_ascii=False)


__all__ = [
    "CatalogInfoTool",
    "ManualCatalogResponse",
    "ManualSourceEntry",
    "extract_public_version",
    "format_manual_catalog_markdown",
]
