"""Typed configuration settings for the DMAI Discord bot loaded via pydantic-settings."""

from __future__ import annotations

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DiscordBotSettings(BaseSettings):
    """Typed environment settings for Discord bot security, threads, MongoDB, and api-agent."""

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
    GUILD_ID: int = Field(
        ...,
        gt=0,
        validation_alias=AliasChoices("GUILD_ID", "guild_id"),
        description="ID del servidor de Discord autorizado.",
    )
    PLAYER_ROLE_ID: int = Field(
        ...,
        gt=0,
        validation_alias=AliasChoices("PLAYER_ROLE_ID", "player_role_id"),
        description="ID del rol de jugador autorizado.",
    )
    SPECIALIZED_CHANNEL_ID: int = Field(
        ...,
        gt=0,
        validation_alias=AliasChoices(
            "SPECIALIZED_CHANNEL_ID",
            "ASSISTANT_CHANNEL_ID",
            "specialized_channel_id",
            "assistant_channel_id",
        ),
        description="ID del canal padre especializado para /asistente.",
    )
    AGENT_API_URL: str = Field(
        default="http://localhost:8000",
        validation_alias=AliasChoices("AGENT_API_URL", "agent_api_url"),
        description="URL base del servicio api-agent.",
    )
    AGENT_API_TIMEOUT_SECONDS: float = Field(
        ...,
        gt=0.0,
        validation_alias=AliasChoices("AGENT_API_TIMEOUT_SECONDS", "agent_api_timeout_seconds"),
        description="Timeout HTTP por consulta hacia api-agent (> 0).",
    )
    MONGO_URI: str = Field(
        ...,
        validation_alias=AliasChoices("MONGO_URI", "mongo_uri", "MONGODB_URI", "mongodb_uri"),
        description="URI de conexión a MongoDB.",
    )
    MONGODB_DB: str = Field(
        ...,
        min_length=1,
        validation_alias=AliasChoices("MONGODB_DB", "mongodb_db"),
        description="Nombre de la base de datos MongoDB.",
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
    def _normalize_agent_api_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("AGENT_API_URL debe comenzar con http:// o https://.")
        return cleaned

    @property
    def discord_token(self) -> SecretStr:
        return self.DISCORD_TOKEN

    @property
    def guild_id(self) -> int:
        return self.GUILD_ID

    @property
    def player_role_id(self) -> int:
        return self.PLAYER_ROLE_ID

    @property
    def specialized_channel_id(self) -> int:
        return self.SPECIALIZED_CHANNEL_ID

    @property
    def agent_api_url(self) -> str:
        return self.AGENT_API_URL

    @property
    def agent_api_timeout_seconds(self) -> float:
        return self.AGENT_API_TIMEOUT_SECONDS

    @property
    def mongo_uri(self) -> str:
        return self.MONGO_URI

    @property
    def mongodb_uri(self) -> str:
        return self.MONGO_URI

    @property
    def mongodb_db(self) -> str:
        return self.MONGODB_DB

    @property
    def discord_max_message_len(self) -> int:
        return self.DISCORD_MAX_MESSAGE_LEN

    @property
    def user_cooldown_seconds(self) -> float:
        return self.USER_COOLDOWN_SECONDS


def get_settings() -> DiscordBotSettings:
    """Return a validated DiscordBotSettings instance from environment / .env."""
    return DiscordBotSettings()
