"""Pydantic v2 schemas for MongoDB session & character persistence and non-linear step suggestion."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SESSION_KEY_PATTERN = re.compile(
    r"^(discord:thread:[A-Za-z0-9_-]+(?::[A-Za-z0-9_-]+)?|discord:dm:[A-Za-z0-9_-]+(?::[A-Za-z0-9_-]+)?|admin:[A-Za-z0-9_-]+)$"
)

ChannelType = Literal["discord_thread", "discord_dm", "admin"]


def derive_channel_type(session_key: str) -> ChannelType:
    """Derive channel_type from normalized session_key prefix."""
    if session_key.startswith("discord:thread:"):
        return "discord_thread"
    if session_key.startswith("discord:dm:"):
        return "discord_dm"
    if session_key.startswith("admin:"):
        return "admin"
    raise ValueError(
        f"session_key '{session_key}' debe seguir el formato 'discord:thread:<id>', 'discord:dm:<id>' o 'admin:<id>'."
    )


class ConversationTurn(BaseModel):
    """Single message turn stored in CharacterSession.recent_messages."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    sources: list[str] = Field(default_factory=list)

    @field_validator("content", mode="before")
    @classmethod
    def _validate_non_empty_content(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("content debe ser una cadena de texto.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("content no puede estar vacío.")
        return cleaned


DisambiguationCategory = Literal["rules", "spell_ability"]


class DisambiguationOption(BaseModel):
    """Concrete alternative presented to the user during HITL disambiguation."""

    model_config = ConfigDict(extra="forbid")

    option_id: int = Field(..., ge=1, le=5)
    category: DisambiguationCategory
    label: str = Field(..., min_length=1, max_length=160)
    target_ref: str = Field(..., min_length=1, max_length=200)
    collection_name: str | None = None
    source_hint: str | None = None

    @field_validator("label", "target_ref", mode="before")
    @classmethod
    def _validate_non_empty_trimmed(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("label y target_ref deben ser cadenas de texto.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("label y target_ref no pueden estar vacíos.")
        return cleaned


class PendingDisambiguation(BaseModel):
    """Temporary session-scoped state representing a query awaiting user clarification."""

    model_config = ConfigDict(extra="forbid")

    original_query: str = Field(..., min_length=1, max_length=4000)
    search_term: str = Field(..., min_length=1, max_length=200)
    options: list[DisambiguationOption] = Field(..., min_length=2, max_length=5)
    additional_matches_count: int = Field(default=0, ge=0)
    retry_count: int = Field(default=0, ge=0, le=1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("original_query", "search_term", mode="before")
    @classmethod
    def _validate_non_empty_query(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("original_query y search_term deben ser cadenas de texto.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("original_query y search_term no pueden estar vacíos.")
        return cleaned

    @model_validator(mode="after")
    def _validate_options_contract(self) -> PendingDisambiguation:
        count = len(self.options)
        if count < 2 or count > 5:
            raise ValueError("options debe contener entre 2 y 5 elementos.")
        categories = {opt.category for opt in self.options}
        if "rules" not in categories or "spell_ability" not in categories:
            raise ValueError(
                "options debe incluir al menos una opción 'rules' y al menos una opción 'spell_ability'."
            )
        ids = [opt.option_id for opt in self.options]
        if ids != list(range(1, count + 1)):
            raise ValueError(
                f"option_id debe ser único y secuencial (1..{count}); recibido {ids}."
            )
        return self


class CharacterSession(BaseModel):
    """Conversational session stored in MongoDB collection 'character_sessions'."""

    model_config = ConfigDict(extra="forbid")

    session_key: str
    channel_type: ChannelType | None = None
    recent_messages: list[ConversationTurn] = Field(default_factory=list)
    active_character_id: str | None = None
    pending_reset_confirmation: bool = False
    pending_disambiguation: PendingDisambiguation | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("session_key", mode="before")
    @classmethod
    def _validate_session_key(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("session_key debe ser una cadena.")
        cleaned = value.strip()
        if not SESSION_KEY_PATTERN.match(cleaned):
            raise ValueError(
                f"session_key '{cleaned}' no cumple el patrón ^(discord:thread:[A-Za-z0-9_-]+|discord:dm:[A-Za-z0-9_-]+|admin:[A-Za-z0-9_-]+)$"
            )
        return cleaned

    @model_validator(mode="after")
    def _populate_channel_type(self) -> CharacterSession:
        expected = derive_channel_type(self.session_key)
        if self.channel_type is None:
            self.channel_type = expected
        elif self.channel_type != expected:
            raise ValueError(
                f"channel_type '{self.channel_type}' no coincide con el prefijo de session_key '{self.session_key}' ({expected})."
            )
        return self


ConversationSession = CharacterSession


class CharacterSheet(BaseModel):
    """Structured character sheet stored in MongoDB collection 'characters' (1:1 active per session_key)."""

    model_config = ConfigDict(extra="forbid")

    character_id: str = Field(default_factory=lambda: str(uuid4()))
    session_key: str
    status: Literal["active", "archived"] = "active"
    name: str | None = None
    raza_linaje: str | None = None
    atributos: dict[str, int] = Field(default_factory=dict)
    talentos: list[str] = Field(default_factory=list)
    rasgos_positivos: list[str] = Field(default_factory=list)
    rasgos_negativos: list[str] = Field(default_factory=list)
    profesion: str | None = None
    hechizos: list[str] = Field(default_factory=list)
    aptitudes_heroicas: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("session_key", mode="before")
    @classmethod
    def _validate_session_key(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("session_key debe ser una cadena.")
        cleaned = value.strip()
        if not SESSION_KEY_PATTERN.match(cleaned):
            raise ValueError(f"session_key '{cleaned}' inválido.")
        return cleaned

    def has_any_progress(self) -> bool:
        """Return True if at least one character creation field has been populated."""
        return bool(
            self.name
            or self.raza_linaje
            or self.atributos
            or self.talentos
            or self.rasgos_positivos
            or self.rasgos_negativos
            or self.profesion
            or self.hechizos
            or self.aptitudes_heroicas
        )


def compute_next_suggested_step(sheet: CharacterSheet | None) -> str:
    """Suggest the first incomplete step in the recommended non-linear order with purpose and expected format."""
    if sheet is None or not sheet.raza_linaje:
        return (
            "Elegir raza o linaje (raza_linaje) — Define tu origen, rasgos raciales base y afinidades iniciales. "
            "Formato esperado: clave: valor (ej. `raza: Enano`) o lenguaje natural (ej. `Elijo la raza Enano`)."
        )
    if not sheet.atributos:
        return (
            "Asignar atributos principales (atributos) — Determina tus capacidades base (Fuerza, Agilidad, Intelecto, "
            "Espíritu, Aguante, Carisma, Destreza, Constitución, Sabiduría, Voluntad o Percepción) para tiradas y requisitos. "
            "Formato esperado: pares atributo y valor numérico (ej. `atributos: Fuerza 14, Agilidad 12` o `con Fuerza 15 y Espíritu 13`)."
        )
    if not sheet.talentos:
        return (
            "Seleccionar talentos (talentos) — Especializaciones y bonificaciones pasivas o activas que potencian a tu personaje. "
            "Formato esperado: `talentos: <lista separada por comas o 'y'>` (ej. `talentos: Puntería, Sigilo`) o lenguaje natural."
        )
    if not sheet.rasgos_positivos and not sheet.rasgos_negativos:
        return (
            "Elegir rasgos positivos y/o negativos (rasgos_positivos / rasgos_negativos) — Ventajas y desventajas narrativas "
            "o mecánicas que personalizan tu ficha. Formato esperado: `rasgos positivos: Valiente` y/o `rasgos negativos: Impulsivo`."
        )
    if not sheet.profesion:
        return (
            "Elegir profesión (profesion) — Define tu oficio de creación, recolección o especialidad secundaria en el mundo. "
            "Formato esperado: clave: valor (ej. `profesion: Herrería`) o lenguaje natural (ej. `Quiero la profesión Alquimia`)."
        )
    if not sheet.hechizos:
        return (
            "Seleccionar hechizos o habilidades iniciales (hechizos) — Conjuros, técnicas o facultades activas que tu personaje "
            "domina al inicio. Formato esperado: `hechizos: <lista separada por comas>` (ej. `hechizos: Bola de Fuego, Escudo Arcano`)."
        )
    if not sheet.aptitudes_heroicas:
        return (
            "Definir aptitudes heroicas (aptitudes_heroicas) — Habilidades culminantes de alto impacto sujetas a los requisitos "
            "del manual. Formato esperado: `aptitudes heroicas: <lista>` (ej. `aptitudes heroicas: Golpe Titánico`)."
        )
    return (
        "Ficha completa: todos los campos principales están registrados. Puedes consultar o modificar cualquier campo en "
        "cualquier momento usando formato `clave: valor` o lenguaje natural (ej. `cambiar profesion: Alquimia`)."
    )


CHARACTER_NODE_ORDER: tuple[str, ...] = (
    "raza_linaje",
    "atributos",
    "talentos",
    "rasgos_positivos",
    "rasgos_negativos",
    "profesion",
    "hechizos",
    "aptitudes_heroicas",
    "resumen",
)


class SessionSummary(BaseModel):
    """Persisted compact summary and active topic for ~8k context management."""

    model_config = ConfigDict(extra="forbid")

    session_key: str
    active_topic: str | None = None
    summary_text: str = ""
    summarized_turn_count: int = Field(default=0, ge=0)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("session_key", mode="before")
    @classmethod
    def _validate_session_key(cls, value: object) -> str:
        if not isinstance(value, str) or not SESSION_KEY_PATTERN.match(value.strip()):
            raise ValueError("session_key inválido en SessionSummary.")
        return value.strip()


class HistorySearchResult(BaseModel):
    """Isolated on-demand search results over a session's conversation history."""

    model_config = ConfigDict(extra="forbid")

    session_key: str
    query: str
    matches: list[ConversationTurn] = Field(default_factory=list)
    total_searched: int = Field(default=0, ge=0)


class Campaign(BaseModel):
    """Persistent RPG campaign isolated by owner_user_id and linked private thread session_key."""

    model_config = ConfigDict(extra="forbid")

    campaign_id: str = Field(default_factory=lambda: str(uuid4()))
    owner_user_id: str = Field(..., min_length=1, max_length=64)
    session_key: str
    title: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    status: Literal["active", "paused", "archived"] = "active"
    character_ids: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("session_key", mode="before")
    @classmethod
    def _validate_session_key(cls, value: object) -> str:
        if not isinstance(value, str) or not SESSION_KEY_PATTERN.match(value.strip()):
            raise ValueError("session_key inválido en Campaign.")
        return value.strip()


class SavedNote(BaseModel):
    """Persistent player note isolated by owner_user_id and session_key."""

    model_config = ConfigDict(extra="forbid")

    note_id: str = Field(default_factory=lambda: str(uuid4()))
    owner_user_id: str = Field(..., min_length=1, max_length=64)
    session_key: str
    campaign_id: str | None = None
    title: str = Field(..., min_length=1, max_length=120)
    content: str = Field(..., min_length=1, max_length=4000)
    tags: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("session_key", mode="before")
    @classmethod
    def _validate_session_key(cls, value: object) -> str:
        if not isinstance(value, str) or not SESSION_KEY_PATTERN.match(value.strip()):
            raise ValueError("session_key inválido en SavedNote.")
        return value.strip()
