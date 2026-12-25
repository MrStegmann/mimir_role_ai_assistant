"""Application settings configured via pydantic-settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment settings for the DMAI RAG corpus, Qdrant, LLM, and MongoDB loaded from .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Qdrant & Corpus (Sprint 1 — URI-only, no TinyDB)
    qdrant_uri: str = Field(
        ...,
        validation_alias=AliasChoices("QDRANT_URI", "qdrant_uri", "QDRANT_URL", "qdrant_url"),
    )
    qdrant_api: str | None = Field(
        default=None,
        validation_alias=AliasChoices("QDRANT_API", "qdrant_api", "QDRANT_API_KEY", "qdrant_api_key"),
    )
    qdrant_collection: str = Field(
        default="dmai_manual",
        validation_alias=AliasChoices("QDRANT_COLLECTION", "qdrant_collection"),
    )
    manual_dir: Path = Field(
        default=Path("docs/manual"),
        validation_alias=AliasChoices("MANUAL_DIR", "manual_dir"),
    )
    embedding_model_name: str = Field(
        default="BAAI/bge-m3",
        validation_alias=AliasChoices("EMBEDDING_MODEL_NAME", "embedding_model_name"),
    )
    embedding_device: str = Field(
        default="cpu",
        validation_alias=AliasChoices("EMBEDDING_DEVICE", "embedding_device"),
    )
    embedding_max_length: int = Field(
        default=1024,
        ge=128,
        le=8192,
        validation_alias=AliasChoices("EMBEDDING_MAX_LENGTH", "embedding_max_length"),
    )
    chunk_max_chars: int = Field(
        default=1800,
        ge=100,
        validation_alias=AliasChoices("CHUNK_MAX_CHARS", "chunk_max_chars"),
    )
    rag_top_k: int = Field(
        default=5,
        ge=1,
        validation_alias=AliasChoices("RAG_TOP_K", "rag_top_k"),
    )
    rag_score_threshold: float | None = Field(
        default=0.015,
        validation_alias=AliasChoices("RAG_SCORE_THRESHOLD", "rag_score_threshold"),
    )
    qdrant_upsert_batch_size: int = Field(
        default=64,
        ge=1,
        validation_alias=AliasChoices("QDRANT_UPSERT_BATCH_SIZE", "qdrant_upsert_batch_size"),
    )

    # External MongoDB & Conversational Session (URI-only, unified persistence)
    mongo_uri: str = Field(
        ...,
        validation_alias=AliasChoices("MONGO_URI", "mongo_uri", "MONGODB_URI", "mongodb_uri"),
    )
    mongodb_agent_db: str = Field(
        default="dmai_agent",
        validation_alias=AliasChoices("MONGODB_AGENT_DB", "mongodb_agent_db"),
        description="Base de datos lógica exclusiva de api-agent en el cluster MongoDB.",
    )
    mongodb_discord_db: str | None = Field(
        default=None,
        validation_alias=AliasChoices("MONGODB_DISCORD_DB", "mongodb_discord_db"),
        description="Opcional; leído solo para validar anti-colisión con MONGODB_AGENT_DB y MONGODB_TELEMETRY_DB.",
    )
    mongodb_telemetry_db: str = Field(
        default="dmai_telemetry",
        validation_alias=AliasChoices("MONGODB_TELEMETRY_DB", "mongodb_telemetry_db"),
        description="Base de datos lógica separada exclusiva para telemetría en el cluster MongoDB.",
    )
    session_history_window: int = Field(
        default=10,
        ge=1,
        validation_alias=AliasChoices("SESSION_HISTORY_WINDOW", "session_history_window"),
    )

    # Local LLM Inference via Ollama (strict .env configuration, zero hardcoded defaults)
    ollama_base_url: str = Field(
        ...,
        validation_alias=AliasChoices("OLLAMA_BASE_URL", "ollama_base_url"),
        description="URL base HTTP/HTTPS de la instancia local de Ollama (obligatoria en .env).",
    )
    ollama_model: str = Field(
        ...,
        validation_alias=AliasChoices("OLLAMA_MODEL", "ollama_model"),
        description="Nombre exacto del modelo configurado en Ollama (obligatorio en .env).",
    )
    ollama_timeout_seconds: float = Field(
        default=120.0,
        gt=0.0,
        validation_alias=AliasChoices("OLLAMA_TIMEOUT_SECONDS", "ollama_timeout_seconds"),
        description="Timeout HTTP maximo por consulta hacia Ollama (> 0.0).",
    )
    ollama_temperature: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices("OLLAMA_TEMPERATURE", "ollama_temperature"),
        description="Temperatura determinista por defecto para clasificacion y formato estructurado (0.0 a 1.0).",
    )
    ollama_conversational_temperature: float = Field(
        default=0.25,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices("OLLAMA_CONVERSATIONAL_TEMPERATURE", "ollama_conversational_temperature"),
        description="Temperatura baja controlada para redaccion conversacional natural en espanol.",
    )
    context_window_max_tokens: int = Field(
        default=8192,
        ge=1024,
        le=131072,
        validation_alias=AliasChoices("CONTEXT_WINDOW_MAX_TOKENS", "context_window_max_tokens"),
        description="Presupuesto maximo de ventana de contexto (~8k por defecto).",
    )
    context_summary_trigger_turns: int = Field(
        default=8,
        ge=4,
        le=100,
        validation_alias=AliasChoices("CONTEXT_SUMMARY_TRIGGER_TURNS", "context_summary_trigger_turns"),
        description="Numero de turnos a partir del cual se compacta un resumen de sesion en MongoDB.",
    )
    ollama_think: bool | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_THINK", "ollama_think"),
        description="Controla el modo thinking en Ollama (true/false; None omite el parametro).",
    )
    llm_generation_timeout_seconds: float = Field(
        default=120.0,
        gt=0.0,
        validation_alias=AliasChoices("LLM_GENERATION_TIMEOUT_SECONDS", "llm_generation_timeout_seconds"),
        description="Presupuesto de generacion LLM; MUST ser menor que AGENT_API_TIMEOUT_SECONDS del bot.",
    )
    rag_context_max_chars: int = Field(
        default=3000,
        ge=200,
        validation_alias=AliasChoices("RAG_CONTEXT_MAX_CHARS", "rag_context_max_chars"),
        description="Presupuesto de caracteres del contexto recuperado enviado al LLM.",
    )

    # Rules/Lore RAG subgraph (feature 006) — sanitized knobs, no secrets
    rules_rag_history_turns: int = Field(
        default=4,
        ge=2,
        le=4,
        validation_alias=AliasChoices("RULES_RAG_HISTORY_TURNS", "rules_rag_history_turns"),
        description="Turnos limpios máximos usados solo para reescribir la consulta (2–4).",
    )
    rules_rag_score_threshold: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices(
            "RULES_RAG_SCORE_THRESHOLD", "rules_rag_score_threshold"
        ),
        description=(
            "Umbral del subgrafo rules_rag calibrado para Qdrant RRF; si no está definido o está vacío "
            "usa 0.25."
        ),
    )
    rules_rag_per_query_k: int = Field(
        default=5,
        ge=1,
        validation_alias=AliasChoices("RULES_RAG_PER_QUERY_K", "rules_rag_per_query_k"),
        description="Resultados Qdrant recuperados por consulta autónoma (>= 1).",
    )
    rules_rag_total_k: int = Field(
        default=6,
        ge=1,
        validation_alias=AliasChoices("RULES_RAG_TOTAL_K", "rules_rag_total_k"),
        description="Evidencia total tras merge/dedup (>= 1).",
    )
    rules_rag_max_generation_attempts: int = Field(
        default=2,
        ge=1,
        le=2,
        validation_alias=AliasChoices(
            "RULES_RAG_MAX_GENERATION_ATTEMPTS", "rules_rag_max_generation_attempts"
        ),
        description="Máximo de intentos de generación (cap duro 2: inicial + un reintento).",
    )
    rules_rag_max_answer_chars: int = Field(
        default=1800,
        ge=200,
        validation_alias=AliasChoices(
            "RULES_RAG_MAX_ANSWER_CHARS", "rules_rag_max_answer_chars"
        ),
        description="Longitud objetivo de la respuesta final en caracteres.",
    )
    rules_rag_rewrite_timeout_seconds: float = Field(
        default=20.0,
        gt=0.0,
        validation_alias=AliasChoices(
            "RULES_RAG_REWRITE_TIMEOUT_SECONDS", "rules_rag_rewrite_timeout_seconds"
        ),
        description="Timeout de la construcción de consultas autónomas (> 0).",
    )
    rules_rag_verify_timeout_seconds: float = Field(
        default=45.0,
        gt=0.0,
        validation_alias=AliasChoices(
            "RULES_RAG_VERIFY_TIMEOUT_SECONDS", "rules_rag_verify_timeout_seconds"
        ),
        description="Timeout de la verificación de fidelidad (> 0).",
    )
    rules_rag_retrieval_timeout_seconds: float = Field(
        default=15.0,
        gt=0.0,
        validation_alias=AliasChoices(
            "RULES_RAG_RETRIEVAL_TIMEOUT_SECONDS", "rules_rag_retrieval_timeout_seconds"
        ),
        description="Timeout de la recuperación Qdrant por consulta (> 0).",
    )

    # Concurrency Control & Observability (Sprint 5)
    inference_max_concurrency: int = Field(
        default=1,
        ge=1,
        validation_alias=AliasChoices("INFERENCE_MAX_CONCURRENCY", "inference_max_concurrency"),
        description="Numero maximo de inferencias del modelo local ejecutadas simultaneamente (>= 1).",
    )
    inference_queue_timeout_seconds: float = Field(
        default=60.0,
        gt=0.0,
        validation_alias=AliasChoices(
            "INFERENCE_QUEUE_TIMEOUT_SECONDS", "inference_queue_timeout_seconds"
        ),
        description="Tiempo maximo de espera en la cola de inferencia (> 0).",
    )
    health_component_timeout_seconds: float = Field(
        default=2.0,
        gt=0.0,
        validation_alias=AliasChoices(
            "HEALTH_COMPONENT_TIMEOUT_SECONDS", "health_component_timeout_seconds"
        ),
        description="Timeout maximo por componente en /health (> 0).",
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        validation_alias=AliasChoices("LOG_LEVEL", "log_level"),
        description="Nivel de registro estructurado del servicio.",
    )

    # Service-to-service authentication for /agent/* endpoints
    agent_service_token: str = Field(
        ...,
        validation_alias=AliasChoices("AGENT_SERVICE_TOKEN", "agent_service_token"),
        description="Token compartido de servicio para autenticar discord-bot ante /agent/* (>= 32 caracteres).",
    )

    # Backoffice Admin Authentication & CORS
    admin_username: str = Field(
        default="admin",
        validation_alias=AliasChoices("ADMIN_USERNAME", "admin_username"),
    )
    admin_password_hash: str = Field(
        ...,
        validation_alias=AliasChoices("ADMIN_PASSWORD_HASH", "admin_password_hash"),
    )
    jwt_secret: str = Field(
        ...,
        validation_alias=AliasChoices("JWT_SECRET", "jwt_secret"),
    )
    jwt_expire_minutes: int = Field(
        default=480,
        ge=1,
        validation_alias=AliasChoices("JWT_EXPIRE_MINUTES", "jwt_expire_minutes"),
    )
    cookie_secure: bool = Field(
        default=False,
        validation_alias=AliasChoices("COOKIE_SECURE", "cookie_secure"),
    )
    backoffice_cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"],
        validation_alias=AliasChoices("BACKOFFICE_CORS_ORIGINS", "backoffice_cors_origins"),
    )

    # Telemetry pipeline & retention (feature 011)
    telemetry_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("TELEMETRY_ENABLED", "telemetry_enabled"),
        description="Activa/desactiva la captura de interacciones LLM en MongoDB.",
    )
    telemetry_retention_days: int = Field(
        default=90,
        ge=1,
        validation_alias=AliasChoices("TELEMETRY_RETENTION_DAYS", "telemetry_retention_days"),
        description="Días de retención automática del índice TTL en telemetry_logs y telemetry_errors.",
    )
    telemetry_max_query_chars: int = Field(
        default=8000,
        ge=200,
        validation_alias=AliasChoices("TELEMETRY_MAX_QUERY_CHARS", "telemetry_max_query_chars"),
        description="Límite máximo de caracteres almacenados para la pregunta del usuario.",
    )
    telemetry_max_response_chars: int = Field(
        default=16000,
        ge=200,
        validation_alias=AliasChoices("TELEMETRY_MAX_RESPONSE_CHARS", "telemetry_max_response_chars"),
        description="Límite máximo de caracteres almacenados para la respuesta del asistente.",
    )
    telemetry_write_timeout_seconds: float = Field(
        default=3.0,
        gt=0.0,
        validation_alias=AliasChoices("TELEMETRY_WRITE_TIMEOUT_SECONDS", "telemetry_write_timeout_seconds"),
        description="Timeout máximo por escritura asíncrona no bloqueante de telemetría.",
    )
    telemetry_export_max_records: int = Field(
        default=5000,
        ge=1,
        validation_alias=AliasChoices("TELEMETRY_EXPORT_MAX_RECORDS", "telemetry_export_max_records"),
        description="Límite máximo de registros por descarga de informe CSV/JSON.",
    )
    telemetry_report_max_records: int = Field(
        default=500,
        ge=1,
        validation_alias=AliasChoices("TELEMETRY_REPORT_MAX_RECORDS", "telemetry_report_max_records"),
        description="Límite máximo de registros seleccionados por reporte profesional en Markdown (.md).",
    )
    telemetry_hash_salt: str | None = Field(
        default=None,
        validation_alias=AliasChoices("TELEMETRY_HASH_SALT", "telemetry_hash_salt"),
        description="Salt opcional para HMAC-SHA256 de user_id_hash (si se omite, deriva de JWT_SECRET).",
    )

    @field_validator("qdrant_uri", "qdrant_collection", "mongo_uri", "mongodb_agent_db", "mongodb_telemetry_db", "ollama_model", mode="before")
    @classmethod
    def _validate_non_empty_str(cls, value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("El valor de configuración no puede estar vacío.")
        return value.strip()

    @field_validator("ollama_base_url", mode="before")
    @classmethod
    def _validate_ollama_base_url(cls, value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("OLLAMA_BASE_URL es obligatorio y no puede estar vacío.")
        cleaned = value.strip()
        if any(ch.isspace() for ch in cleaned):
            raise ValueError("OLLAMA_BASE_URL no puede contener espacios internos.")
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                "OLLAMA_BASE_URL debe ser una URL válida con esquema http:// o https:// y host."
            )
        return cleaned.rstrip("/")

    @field_validator("backoffice_cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return ["http://localhost:5173", "http://localhost:3000"]
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return ["http://localhost:5173", "http://localhost:3000"]

    @field_validator("admin_password_hash", mode="before")
    @classmethod
    def _normalize_bcrypt_hash(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("ADMIN_PASSWORD_HASH debe ser un hash bcrypt válido.")
        cleaned = value.strip()
        if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ("'", '"'):
            cleaned = cleaned[1:-1].strip()
        if cleaned.startswith("$$2"):
            cleaned = cleaned.replace("$$", "$")
        if (
            not cleaned
            or not cleaned.startswith(("$2a$", "$2b$", "$2y$"))
            or len(cleaned) < 59
        ):
            raise ValueError(
                "ADMIN_PASSWORD_HASH es obligatorio y debe tener formato bcrypt válido ($2a$/$2b$/$2y$)."
            )
        return cleaned

    @field_validator("jwt_secret", mode="before")
    @classmethod
    def _validate_jwt_secret(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("JWT_SECRET es obligatorio y debe ser una cadena.")
        cleaned = value.strip()
        placeholders = {
            "replace_with_random_secret_at_least_32_characters",
            "changeme",
            "secret",
            "default",
            "your_jwt_secret_here",
        }
        if len(cleaned) < 32 or cleaned.lower() in placeholders or "replace_with_" in cleaned.lower():
            raise ValueError(
                "JWT_SECRET es obligatorio, debe tener al menos 32 caracteres y no puede ser un valor de ejemplo."
            )
        return cleaned

    @field_validator("agent_service_token", mode="before")
    @classmethod
    def _validate_agent_service_token(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("AGENT_SERVICE_TOKEN es obligatorio y debe ser una cadena.")
        cleaned = value.strip()
        placeholders = {
            "replace_with_random_service_token_at_least_32_characters",
            "changeme",
            "secret",
            "default",
        }
        if len(cleaned) < 32 or cleaned.lower() in placeholders or "replace_with_" in cleaned.lower():
            raise ValueError(
                "AGENT_SERVICE_TOKEN es obligatorio, debe tener al menos 32 caracteres y no puede ser un valor de ejemplo."
            )
        return cleaned

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: Any) -> str:
        if isinstance(value, str) and value.strip():
            return value.strip().upper()
        return "INFO"

    @property
    def OLLAMA_BASE_URL(self) -> str:
        return self.ollama_base_url

    @property
    def OLLAMA_MODEL(self) -> str:
        return self.ollama_model

    @property
    def OLLAMA_TIMEOUT_SECONDS(self) -> float:
        return self.ollama_timeout_seconds

    @property
    def OLLAMA_TEMPERATURE(self) -> float:
        return self.ollama_temperature

    @property
    def OLLAMA_THINK(self) -> bool | None:
        return self.ollama_think

    @property
    def llm_model_id(self) -> str:
        return self.ollama_model

    @property
    def INFERENCE_MAX_CONCURRENCY(self) -> int:
        return self.inference_max_concurrency

    @property
    def INFERENCE_QUEUE_TIMEOUT_SECONDS(self) -> float:
        return self.inference_queue_timeout_seconds

    @property
    def HEALTH_COMPONENT_TIMEOUT_SECONDS(self) -> float:
        return self.health_component_timeout_seconds

    @property
    def LOG_LEVEL(self) -> str:
        return self.log_level

    @property
    def effective_rules_rag_score_threshold(self) -> float:
        """Threshold for rules_rag calibrated for Qdrant RRF scores: 0.25 when unset.

        Never silently inherits the legacy RAG_SCORE_THRESHOLD default (0.015).
        """
        if self.rules_rag_score_threshold is not None:
            return float(self.rules_rag_score_threshold)
        return 0.25

    @property
    def RULES_RAG_HISTORY_TURNS(self) -> int:
        return self.rules_rag_history_turns

    @property
    def RULES_RAG_SCORE_THRESHOLD(self) -> float:
        return self.effective_rules_rag_score_threshold

    @property
    def RULES_RAG_PER_QUERY_K(self) -> int:
        return self.rules_rag_per_query_k

    @property
    def RULES_RAG_TOTAL_K(self) -> int:
        return self.rules_rag_total_k

    @property
    def RULES_RAG_MAX_GENERATION_ATTEMPTS(self) -> int:
        return self.rules_rag_max_generation_attempts

    @property
    def RULES_RAG_MAX_ANSWER_CHARS(self) -> int:
        return self.rules_rag_max_answer_chars

    @property
    def RULES_RAG_REWRITE_TIMEOUT_SECONDS(self) -> float:
        return self.rules_rag_rewrite_timeout_seconds

    @property
    def RULES_RAG_VERIFY_TIMEOUT_SECONDS(self) -> float:
        return self.rules_rag_verify_timeout_seconds

    @property
    def RULES_RAG_RETRIEVAL_TIMEOUT_SECONDS(self) -> float:
        return self.rules_rag_retrieval_timeout_seconds

    @property
    def qdrant_url(self) -> str:
        return self.qdrant_uri

    @property
    def mongodb_uri(self) -> str:
        return self.mongo_uri

    @field_validator("rag_score_threshold", "rules_rag_score_threshold", "qdrant_api", "ollama_think", "mongodb_discord_db", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped if stripped else None
        return value

    @model_validator(mode="after")
    def _validate_mongodb_domain_separation(self) -> Settings:
        agent_db = self.mongodb_agent_db.strip().lower()
        telemetry_db = self.mongodb_telemetry_db.strip().lower()
        if agent_db == telemetry_db:
            raise ValueError(
                "MONGODB_TELEMETRY_DB debe apuntar a una base de datos distinta de MONGODB_AGENT_DB."
            )
        if self.mongodb_discord_db is not None:
            discord_db = self.mongodb_discord_db.strip().lower()
            if agent_db == discord_db:
                raise ValueError(
                    "MONGODB_AGENT_DB y MONGODB_DISCORD_DB deben apuntar a bases de datos distintas."
                )
            if telemetry_db == discord_db:
                raise ValueError(
                    "MONGODB_TELEMETRY_DB debe apuntar a una base de datos distinta de MONGODB_DISCORD_DB."
                )
        return self


def get_settings() -> Settings:
    """Return a fresh Settings instance loaded from environment / .env."""
    return Settings()
