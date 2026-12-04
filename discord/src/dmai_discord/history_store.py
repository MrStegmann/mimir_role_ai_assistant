"""MongoDB persistence and bounded in-memory cache for isolated per-session Discord chat history."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import PyMongoError

from dmai_discord.ollama_client import OllamaChatMessage, SESSION_KEY_PATTERN


def _ensure_utc(value: datetime) -> datetime:
    """Normalize naive datetimes as UTC and convert aware datetimes to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class SessionMessageRecord(BaseModel):
    """Single persisted conversational turn scoped strictly to a Discord session_key."""

    model_config = ConfigDict(extra="forbid")

    session_key: str = Field(
        ...,
        description="Clave de sesión aislada: discord:thread:<id> o discord:dm:<id>.",
    )
    role: Literal["user", "assistant"] = Field(
        ...,
        description="Rol del turno dentro de la conversación con Ollama.",
    )
    content: str = Field(
        ...,
        min_length=1,
        description="Contenido no vacío del mensaje.",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Marca temporal UTC de registro del turno.",
    )

    @field_validator("session_key", mode="before")
    @classmethod
    def _validate_session_key(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("session_key debe ser una cadena.")
        cleaned = value.strip()
        if not SESSION_KEY_PATTERN.match(cleaned):
            raise ValueError(
                "session_key debe cumplir el patrón discord:thread:<id> o discord:dm:<id>."
            )
        return cleaned

    @field_validator("content", mode="before")
    @classmethod
    def _validate_content(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("content debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("content no puede estar vacío.")
        return cleaned

    @field_validator("created_at", mode="after")
    @classmethod
    def _normalize_created_at(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class SessionHistoryStore:
    """Manages isolated per-session history in MongoDB (discord_session_history) with read-through cache."""

    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        client: Any | None = None,
        collection: Any | None = None,
        window_size: int = 10,
        server_selection_timeout_ms: int = 2000,
    ) -> None:
        if window_size < 1:
            raise ValueError("window_size debe ser >= 1.")
        self.uri = uri or ""
        self.db_name = db_name or ""
        self.window_size = window_size
        self._owns_client = client is None and collection is None
        if collection is not None:
            self._client = client
            self.collection = collection
        else:
            if client is None and not uri:
                raise ValueError("MONGO_URI es obligatorio cuando no se inyecta cliente o colección.")
            if not db_name:
                raise ValueError("MONGODB_DB es obligatorio cuando no se inyecta una colección.")
            self._client = client or AsyncIOMotorClient(
                self.uri,
                serverSelectionTimeoutMS=server_selection_timeout_ms,
                connectTimeoutMS=server_selection_timeout_ms,
                tz_aware=True,
                tzinfo=timezone.utc,
            )
            self.collection = self._client[db_name]["discord_session_history"]

        self._cache: dict[str, list[SessionMessageRecord]] = {}
        self._hydrated_sessions: set[str] = set()
        self._last_ts: dict[str, datetime] = {}
        self._indexes_ensured = False

    @staticmethod
    def _validate_session_key(session_key: str) -> str:
        cleaned = session_key.strip()
        if not SESSION_KEY_PATTERN.match(cleaned):
            raise ValueError(
                "session_key debe cumplir el patrón discord:thread:<id> o discord:dm:<id>."
            )
        return cleaned

    async def ensure_indexes(self) -> bool:
        """Create compound index idx_discord_history_session_created on discord_session_history."""
        try:
            await self.collection.create_index(
                [("session_key", ASCENDING), ("created_at", ASCENDING)],
                unique=False,
                name="idx_discord_history_session_created",
            )
            self._indexes_ensured = True
            return True
        except PyMongoError as exc:
            logger.warning(
                f"No se pudieron crear índices en discord_session_history: {exc}"
            )
            return False

    async def get_recent_messages(
        self,
        session_key: str,
        limit: int | None = None,
    ) -> list[OllamaChatMessage]:
        """Return up to `limit` (or `window_size`) most recent turns for `session_key` in chronological order."""
        cleaned_key = self._validate_session_key(session_key)
        window = self.window_size if limit is None else limit
        if window < 1:
            raise ValueError("limit debe ser >= 1.")

        if cleaned_key in self._hydrated_sessions and window <= self.window_size:
            cached = self._cache.get(cleaned_key, [])
            return [
                OllamaChatMessage(role=record.role, content=record.content)
                for record in cached[-window:]
            ]

        try:
            cursor = (
                self.collection.find({"session_key": cleaned_key})
                .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
                .limit(window)
            )
            docs = await cursor.to_list(length=window)
            chronological_docs = list(reversed(docs))
            records: list[SessionMessageRecord] = []
            for doc in chronological_docs:
                clean_doc = {k: v for k, v in doc.items() if k != "_id"}
                records.append(SessionMessageRecord.model_validate(clean_doc))

            if records:
                latest_record_ts = _ensure_utc(records[-1].created_at)
                existing_last_ts = self._last_ts.get(cleaned_key)
                self._last_ts[cleaned_key] = (
                    max(_ensure_utc(existing_last_ts), latest_record_ts)
                    if existing_last_ts is not None
                    else latest_record_ts
                )
            self._cache[cleaned_key] = records[-self.window_size :]
            if window >= self.window_size:
                self._hydrated_sessions.add(cleaned_key)
            return [
                OllamaChatMessage(role=record.role, content=record.content)
                for record in records[-window:]
            ]
        except PyMongoError as exc:
            logger.warning(
                f"Error consultando historial en MongoDB para {cleaned_key}: {exc}. "
                "Usando caché en memoria."
            )
            fallback = self._cache.get(cleaned_key, [])
            return [
                OllamaChatMessage(role=record.role, content=record.content)
                for record in fallback[-window:]
            ]

    async def append_exchange(
        self,
        *,
        session_key: str,
        user_content: str,
        assistant_content: str,
    ) -> tuple[SessionMessageRecord, SessionMessageRecord]:
        """Persist a (user, assistant) exchange with strictly monotonic UTC timestamps."""
        cleaned_key = self._validate_session_key(session_key)

        now = datetime.now(timezone.utc)
        raw_prev_ts = self._last_ts.get(cleaned_key)
        prev_ts = _ensure_utc(raw_prev_ts) if raw_prev_ts is not None else None
        cached = self._cache.get(cleaned_key, [])
        if cached:
            cached_last_ts = _ensure_utc(cached[-1].created_at)
            if prev_ts is None or cached_last_ts > prev_ts:
                prev_ts = cached_last_ts

        user_ts = now if (prev_ts is None or now > prev_ts) else prev_ts + timedelta(microseconds=1)
        assistant_ts = user_ts + timedelta(microseconds=1)

        user_record = SessionMessageRecord(
            session_key=cleaned_key,
            role="user",
            content=user_content,
            created_at=user_ts,
        )
        assistant_record = SessionMessageRecord(
            session_key=cleaned_key,
            role="assistant",
            content=assistant_content,
            created_at=assistant_ts,
        )

        self._last_ts[cleaned_key] = assistant_ts
        updated_cache = list(cached)
        updated_cache.extend([user_record, assistant_record])
        self._cache[cleaned_key] = updated_cache[-self.window_size :]

        try:
            await self.collection.insert_many(
                [
                    user_record.model_dump(mode="python"),
                    assistant_record.model_dump(mode="python"),
                ]
            )
        except PyMongoError as exc:
            logger.warning(
                f"Error persistiendo historial en MongoDB para {cleaned_key}: {exc}. "
                "El intercambio se mantiene en caché en memoria."
            )

        return user_record, assistant_record

    def close(self) -> None:
        """Close the underlying Motor client if owned by this store."""
        if self._owns_client and self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
