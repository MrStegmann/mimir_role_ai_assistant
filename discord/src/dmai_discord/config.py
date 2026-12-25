"""Typed configuration settings for the DMAI Discord bot loaded via pydantic-settings."""

from __future__ import annotations

from urllib.parse import urlparse

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DiscordBotSettings(BaseSettings):
    """Typed environment settings for Discord bot security, threads, MongoDB, and local Ollama."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    DISCORD_TOKEN: SecretStr = Field(
        ...,
        validation_alias=AliasChoices("DISCORD_TOKEN", "discord_token"),
        description="Token del bot en Discord Developer Portal.",
    )
    GUILD_ID: int | None = Field(
        default=None,
        gt=0,
        validation_alias=AliasChoices("GUILD_ID", "guild_id"),
        description="Opcional/legado. El bot opera en todos los servidores donde esté invitado.",
    )
    PLAYER_ROLE_ID: int | None = Field(
        default=None,
        gt=0,
        validation_alias=AliasChoices("PLAYER_ROLE_ID", "player_role_id"),
        description="Opcional/legado. El rol autorizado se configura dinámicamente con /set-rol.",
    )
    SPECIALIZED_CHANNEL_ID: int | None = Field(
        default=None,
        gt=0,
        validation_alias=AliasChoices(
            "SPECIALIZED_CHANNEL_ID",
            "ASSISTANT_CHANNEL_ID",
            "specialized_channel_id",
            "assistant_channel_id",
        ),
        description="Opcional/legado. El canal permitido se configura dinámicamente con /set-channel.",
    )
    AGENT_API_URL: str = Field(
        ...,
        validation_alias=AliasChoices("AGENT_API_URL", "agent_api_url", "RAG_CONTEXT_API_URL"),
        description="URL base HTTP/HTTPS del servicio api-agent (obligatoria en .env).",
    )
    AGENT_API_TIMEOUT_SECONDS: float = Field(
        default=120.0,
        gt=0.0,
        validation_alias=AliasChoices("AGENT_API_TIMEOUT_SECONDS", "agent_api_timeout_seconds"),
        description="Timeout HTTP por consulta hacia api-agent (> 0.0).",
    )
    AGENT_SERVICE_TOKEN: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("AGENT_SERVICE_TOKEN", "agent_service_token"),
        description="Token compartido de servicio enviado en X-Agent-Service-Token hacia api-agent.",
    )
    OLLAMA_BASE_URL: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_BASE_URL", "ollama_base_url"),
        description="Opcional/legado en discord-bot (la inferencia reside en api-agent).",
    )
    OLLAMA_MODEL: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_MODEL", "ollama_model"),
        description="Opcional/legado en discord-bot (la inferencia reside en api-agent).",
    )
    OLLAMA_TIMEOUT_SECONDS: float = Field(
        default=120.0,
        gt=0.0,
        validation_alias=AliasChoices("OLLAMA_TIMEOUT_SECONDS", "ollama_timeout_seconds"),
        description="Timeout HTTP por consulta hacia Ollama (> 0.0).",
    )
    OLLAMA_TEMPERATURE: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices("OLLAMA_TEMPERATURE", "ollama_temperature"),
        description="Temperatura de generación para Ollama (0.0 a 1.0).",
    )
    OLLAMA_THINK: bool | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_THINK", "ollama_think"),
        description="Controla el modo thinking en Ollama (true/false; None omite el parámetro).",
    )
    RAG_CONTEXT_API_URL: str | None = Field(
        default=None,
        validation_alias=AliasChoices("RAG_CONTEXT_API_URL", "rag_context_api_url"),
        description="URL base opcional para consumo de guardrails y contexto RAG (POST /agent/context).",
    )
    RAG_CONTEXT_TIMEOUT_SECONDS: float = Field(
        default=60.0,
        gt=0.0,
        validation_alias=AliasChoices("RAG_CONTEXT_TIMEOUT_SECONDS", "rag_context_timeout_seconds"),
        description="Timeout HTTP máximo para consultas de contexto RAG en POST /agent/context (> 0.0).",
    )
    SESSION_HISTORY_WINDOW: int = Field(
        default=10,
        ge=1,
        le=100,
        validation_alias=AliasChoices("SESSION_HISTORY_WINDOW", "session_history_window"),
        description="Número máximo de mensajes recientes por sesión enviados a Ollama (1..100).",
    )
    MONGO_URI: str = Field(
        ...,
        validation_alias=AliasChoices("MONGO_URI", "mongo_uri", "MONGODB_URI", "mongodb_uri"),
        description="URI de conexión a MongoDB.",
    )
    MONGODB_DISCORD_DB: str = Field(
        default="dmai_discord",
        min_length=1,
        validation_alias=AliasChoices("MONGODB_DISCORD_DB", "mongodb_discord_db"),
        description="Nombre de la base de datos lógica exclusiva de discord-bot en MongoDB.",
    )
    MONGODB_AGENT_DB: str | None = Field(
        default=None,
        validation_alias=AliasChoices("MONGODB_AGENT_DB", "mongodb_agent_db"),
        description="Opcional; leído solo para validar anti-colisión con MONGODB_DISCORD_DB.",
    )
    DISCORD_MAX_MESSAGE_LEN: int = Field(
        ...,
        ge=1,
        le=2000,
        validation_alias=AliasChoices("DISCORD_MAX_MESSAGE_LEN", "discord_max_message_len"),
        description="Límite máximo de caracteres por mensaje en Discord (1..2000).",
    )
    USER_COOLDOWN_SECONDS: float = Field(
        default=5.0,
        validation_alias=AliasChoices("USER_COOLDOWN_SECONDS", "user_cooldown_seconds"),
        description="Intervalo mínimo en segundos entre consultas de un mismo usuario (<= 0 desactiva).",
    )

    @field_validator("GUILD_ID", "PLAYER_ROLE_ID", "SPECIALIZED_CHANNEL_ID", mode="before")
    @classmethod
    def _parse_optional_positive_int(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("USER_COOLDOWN_SECONDS", mode="before")
    @classmethod
    def _parse_user_cooldown_seconds(cls, value: object) -> float:
        if value is None:
            return 5.0
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return 5.0
            try:
                parsed = float(stripped)
            except ValueError:
                return 5.0
            return parsed
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        return 5.0

    @field_validator("DISCORD_TOKEN")
    @classmethod
    def _validate_non_empty_token(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("DISCORD_TOKEN no puede estar vacío.")
        return value

    @field_validator("AGENT_API_URL")
    @classmethod
    def _validate_agent_api_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("AGENT_API_URL es obligatorio y no puede estar vacío.")
        if any(ch.isspace() for ch in cleaned):
            raise ValueError("AGENT_API_URL no puede contener espacios internos.")
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                "AGENT_API_URL debe ser una URL válida con esquema http:// o https:// y host."
            )
        return cleaned.rstrip("/")

    @field_validator("OLLAMA_BASE_URL", mode="before")
    @classmethod
    def _validate_ollama_base_url(cls, value: object) -> str | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        cleaned = str(value).strip()
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                "OLLAMA_BASE_URL debe ser una URL válida con esquema http:// o https:// y host."
            )
        return cleaned.rstrip("/")

    @field_validator("OLLAMA_MODEL", mode="before")
    @classmethod
    def _validate_ollama_model(cls, value: object) -> str | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return str(value).strip()

    @field_validator("OLLAMA_THINK", mode="before")
    @classmethod
    def _parse_ollama_think(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("RAG_CONTEXT_API_URL", mode="before")
    @classmethod
    def _validate_rag_context_api_url(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("RAG_CONTEXT_API_URL debe ser una cadena de texto válida.")
        cleaned = value.strip()
        if not cleaned:
            return None
        if any(ch.isspace() for ch in cleaned):
            raise ValueError("RAG_CONTEXT_API_URL no puede contener espacios internos.")
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                "RAG_CONTEXT_API_URL debe ser una URL válida con esquema http:// o https:// y host."
            )
        return cleaned.rstrip("/")

    @field_validator("MONGO_URI")
    @classmethod
    def _validate_mongo_uri(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("MONGO_URI no puede estar vacío.")
        return cleaned

    @property
    def discord_token(self) -> SecretStr:
        return self.DISCORD_TOKEN

    @property
    def guild_id(self) -> int | None:
        return self.GUILD_ID

    @property
    def player_role_id(self) -> int | None:
        return self.PLAYER_ROLE_ID

    @property
    def specialized_channel_id(self) -> int | None:
        return self.SPECIALIZED_CHANNEL_ID

    @property
    def agent_api_url(self) -> str:
        return self.AGENT_API_URL

    @property
    def agent_api_timeout_seconds(self) -> float:
        return self.AGENT_API_TIMEOUT_SECONDS

    @property
    def agent_service_token(self) -> SecretStr:
        return self.AGENT_SERVICE_TOKEN

    @property
    def ollama_base_url(self) -> str | None:
        return self.OLLAMA_BASE_URL

    @property
    def ollama_model(self) -> str | None:
        return self.OLLAMA_MODEL

    @property
    def ollama_timeout_seconds(self) -> float:
        return self.OLLAMA_TIMEOUT_SECONDS

    @property
    def ollama_temperature(self) -> float:
        return self.OLLAMA_TEMPERATURE

    @property
    def ollama_think(self) -> bool | None:
        return self.OLLAMA_THINK

    @property
    def rag_context_api_url(self) -> str | None:
        return self.RAG_CONTEXT_API_URL

    @property
    def rag_context_timeout_seconds(self) -> float:
        return self.RAG_CONTEXT_TIMEOUT_SECONDS

    @property
    def session_history_window(self) -> int:
        return self.SESSION_HISTORY_WINDOW

    @property
    def mongo_uri(self) -> str:
        return self.MONGO_URI

    @property
    def mongodb_uri(self) -> str:
        return self.MONGO_URI

    @field_validator("MONGODB_DISCORD_DB", mode="before")
    @classmethod
    def _validate_mongodb_discord_db(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("MONGODB_DISCORD_DB es obligatorio y no puede estar vacío.")
        return value.strip()

    @field_validator("MONGODB_AGENT_DB", mode="before")
    @classmethod
    def _validate_mongodb_agent_db(cls, value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return str(value).strip() or None

    @model_validator(mode="after")
    def _validate_mongodb_domain_separation(self) -> DiscordBotSettings:
        if (
            self.MONGODB_AGENT_DB is not None
            and self.MONGODB_DISCORD_DB.strip().lower() == self.MONGODB_AGENT_DB.strip().lower()
        ):
            raise ValueError(
                "MONGODB_DISCORD_DB y MONGODB_AGENT_DB deben apuntar a bases de datos distintas."
            )
        return self

    @property
    def mongodb_discord_db(self) -> str:
        return self.MONGODB_DISCORD_DB

    @property
    def discord_max_message_len(self) -> int:
        return self.DISCORD_MAX_MESSAGE_LEN

    @property
    def user_cooldown_seconds(self) -> float:
        return self.USER_COOLDOWN_SECONDS


def get_settings() -> DiscordBotSettings:
    """Return a validated DiscordBotSettings instance from environment / .env."""
    return DiscordBotSettings()
