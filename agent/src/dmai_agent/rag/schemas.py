"""Pydantic v2 schemas for corpus chunking, metadata contract, hybrid search, and document sync."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ConfigDict, Field, field_validator

TipoContenido = Literal[
    "regla",
    "hechizo",
    "clase",
    "profesion",
    "equipo",
    "heroica",
    "rasgo",
    "habilidad",
]

VALID_TIPOS: tuple[TipoContenido, ...] = (
    "regla",
    "hechizo",
    "clase",
    "profesion",
    "equipo",
    "heroica",
    "rasgo",
    "habilidad",
)

CategoriaDominio = Literal[
    "combate",
    "magia_arcana",
    "luz_sagrada",
    "naturaleza",
    "sombras",
    "nigromancia",
    "elune",
    "chi",
    "elemental",
    "magia_vil",
    "runas",
    "razas_linajes",
    "atributos_talentos",
    "habilidades",
    "rasgos",
    "profesiones",
    "equipo",
    "progresion",
    "estados_heridas",
    "mascotas_invocaciones",
    "aptitudes_heroicas",
    "reglas_sistema",
    "general",
]

VALID_CATEGORIAS: tuple[CategoriaDominio, ...] = (
    "combate",
    "magia_arcana",
    "luz_sagrada",
    "naturaleza",
    "sombras",
    "nigromancia",
    "elune",
    "chi",
    "elemental",
    "magia_vil",
    "runas",
    "razas_linajes",
    "atributos_talentos",
    "habilidades",
    "rasgos",
    "profesiones",
    "equipo",
    "progresion",
    "estados_heridas",
    "mascotas_invocaciones",
    "aptitudes_heroicas",
    "reglas_sistema",
    "general",
)

DOC_ID_PATTERN = re.compile(r"^[a-z0-9_]+$")


def build_chunk_id(doc_id: str, chunk_index: int) -> str:
    """Build deterministic UUIDv5 string from '{doc_id}:{chunk_index}'."""
    return str(uuid5(NAMESPACE_URL, f"{doc_id}:{chunk_index}"))


class ChunkPayload(BaseModel):
    """Metadata contract stored in Qdrant payload (5 mandatory fields + optional version/status)."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str = Field(..., description="Identificador normalizado del archivo origen sin extensión.")
    tipo: TipoContenido = Field(..., description="Clasificación estructural de la unidad lógica.")
    categoria: CategoriaDominio = Field(..., description="Dominio temático del vocabulario controlado.")
    nivel_rango: str = Field(..., description="Nivel, rango o categoría de poder (respaldo 'general').")
    fuente: str = Field(..., description="Referencia de trazabilidad '{filename} :: {section_or_row}'.")
    version: str = Field(
        default="v1.0",
        description="Versión del documento del manual (ej. 'v1.0', 'v2.0').",
    )
    status: Literal["oficial", "borrador", "deprecado"] = Field(
        default="oficial",
        description="Estado editorial del documento del manual.",
    )

    @field_validator("doc_id", "nivel_rango", "fuente", "version", mode="before")
    @classmethod
    def _validate_non_empty_string(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("El campo debe ser una cadena de texto no vacía.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El campo no puede estar vacío ni contener solo espacios.")
        return cleaned

    @field_validator("doc_id")
    @classmethod
    def _validate_doc_id_pattern(cls, value: str) -> str:
        if not DOC_ID_PATTERN.match(value):
            raise ValueError(f"doc_id '{value}' debe cumplir el patrón ASCII minúsculas [a-z0-9_]+.")
        return value


class ChunkUnit(BaseModel):
    """Self-contained logical knowledge unit ready for embedding and Qdrant indexing."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(..., description="UUIDv5 determinista generado desde '{doc_id}:{chunk_index}'.")
    chunk_index: int = Field(..., ge=0, description="Índice secuencial dentro del documento.")
    text: str = Field(..., description="Contenido textual completo y autoexplicativo.")
    payload: ChunkPayload = Field(..., description="Contrato de metadatos validado.")

    @field_validator("chunk_id", "text", mode="before")
    @classmethod
    def _validate_non_empty_text(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("El campo debe ser una cadena de texto.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El campo no puede estar vacío.")
        return cleaned


class SearchFilter(BaseModel):
    """Optional metadata filters for hybrid retrieval."""

    model_config = ConfigDict(extra="forbid")

    tipo: TipoContenido | None = None
    categoria: CategoriaDominio | None = None
    doc_id: str | None = None

    @field_validator("doc_id", mode="before")
    @classmethod
    def _clean_optional_doc_id(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("doc_id debe ser una cadena.")
        cleaned = value.strip()
        return cleaned or None


class SearchResult(BaseModel):
    """Result returned by HybridRetriever.search."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    text: str
    score: float
    payload: ChunkPayload


class DocumentRecord(BaseModel):
    """Document synchronization record stored in MongoDB 'documents' collection."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    filename: str
    file_type: Literal["md", "txt", "csv"]
    status: Literal["indexed", "error"]
    chunk_count: int = Field(..., ge=0)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    error_message: str | None = None

    @field_validator("doc_id", "filename", mode="before")
    @classmethod
    def _validate_non_empty(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("El campo no puede estar vacío.")
        return value.strip()

    @field_validator("doc_id")
    @classmethod
    def _validate_doc_id(cls, value: str) -> str:
        if not DOC_ID_PATTERN.match(value):
            raise ValueError(f"doc_id '{value}' debe cumplir [a-z0-9_]+.")
        return value
