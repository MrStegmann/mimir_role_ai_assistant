"""MongoDB persistence and in-memory cache for private thread ownership (discord_threads collection)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pymongo import ASCENDING
from pymongo.errors import PyMongoError


def _ensure_utc(value: datetime) -> datetime:
    """Normalize naive datetimes as UTC and convert aware datetimes to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class ThreadSessionRecord(BaseModel):
    """Persistent mapping linking a Discord private thread to its authorized player owner."""

    model_config = ConfigDict(extra="forbid")

    thread_id: int = Field(..., gt=0, description="ID único del hilo privado en Discord.")
    owner_user_id: int = Field(..., gt=0, description="ID del jugador propietario en Discord.")
    guild_id: int = Field(..., gt=0, description="ID del servidor de Discord.")
    channel_id: int = Field(..., gt=0, description="ID del canal especializado padre (SPECIALIZED_CHANNEL_ID).")
    session_key: str = Field(..., description="Clave normalizada discord:thread:<thread_id>.")
    thread_purpose: Literal["assistant", "character", "campaign", "notes"] = Field(
        default="assistant",
        description="Propósito del hilo privado exclusivo del creador.",
    )
    linked_entity_id: str | None = Field(
        default=None,
        description="ID opcional de ficha, campaña o nota vinculada.",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Marca temporal UTC de creación del hilo.",
    )
    last_activity_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Marca temporal UTC de la última actividad procesada en el hilo.",
    )

    @field_validator("created_at", "last_activity_at", mode="after")
    @classmethod
    def _normalize_timestamps(cls, value: datetime) -> datetime:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _validate_session_key_matches_thread_id(self) -> ThreadSessionRecord:
        expected = f"discord:thread:{self.thread_id}"
        if self.session_key != expected:
            raise ValueError(
                f"session_key debe coincidir exactamente con '{expected}' (recibido: '{self.session_key}')."
            )
        return self


class ThreadSessionStore:
    """Manages discord_threads in MongoDB via Motor with an in-memory read-through cache."""

    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        client: Any | None = None,
        collection: Any | None = None,
        server_selection_timeout_ms: int = 2000,
    ) -> None:
        self.uri = uri or ""
        self.db_name = db_name or ""
        self._owns_client = client is None and collection is None
        if collection is not None:
            self._client = client
            self.collection = collection
        else:
            if client is None and not uri:
                raise ValueError("MONGO_URI es obligatorio cuando no se inyecta cliente o colección.")
            if not db_name:
                raise ValueError("MONGODB_DISCORD_DB es obligatorio cuando no se inyecta una colección.")
            self._client = client or AsyncIOMotorClient(
                self.uri,
                serverSelectionTimeoutMS=server_selection_timeout_ms,
                connectTimeoutMS=server_selection_timeout_ms,
                tz_aware=True,
                tzinfo=timezone.utc,
            )
            self.collection = self._client[db_name]["discord_threads"]
        self._cache: dict[int, ThreadSessionRecord] = {}
        self._indexes_ensured = False

    async def ensure_indexes(self) -> bool:
        """Create uq_thread_id (unique) and idx_guild_owner_threads composite index on discord_threads."""
        try:
            await self.collection.create_index(
                [("thread_id", ASCENDING)],
                unique=True,
                name="uq_thread_id",
            )
            await self.collection.create_index(
                [("guild_id", ASCENDING), ("owner_user_id", ASCENDING)],
                unique=False,
                name="idx_guild_owner_threads",
            )
            self._indexes_ensured = True
            return True
        except PyMongoError as exc:
            logger.warning(f"No se pudieron crear índices en discord_threads: {exc}")
            return False

    async def register_thread(
        self,
        thread_id: int,
        owner_user_id: int,
        guild_id: int,
        channel_id: int,
        thread_purpose: Literal["assistant", "character", "campaign", "notes"] = "assistant",
        linked_entity_id: str | None = None,
    ) -> ThreadSessionRecord:
        """Create, persist in MongoDB, and cache a new ThreadSessionRecord."""
        now = datetime.now(timezone.utc)
        record = ThreadSessionRecord(
            thread_id=thread_id,
            owner_user_id=owner_user_id,
            guild_id=guild_id,
            channel_id=channel_id,
            session_key=f"discord:thread:{thread_id}",
            thread_purpose=thread_purpose,
            linked_entity_id=linked_entity_id,
            created_at=now,
            last_activity_at=now,
        )
        self._cache[thread_id] = record
        try:
            await self.collection.update_one(
                {"thread_id": thread_id},
                {"$set": record.model_dump(mode="python")},
                upsert=True,
            )
        except PyMongoError as exc:
            logger.error(
                f"Error persistiendo ThreadSessionRecord en MongoDB para thread_id={thread_id}: {exc}"
            )
            raise
        return record

    async def get_by_thread_id(self, thread_id: int) -> ThreadSessionRecord | None:
        """Return ThreadSessionRecord from in-memory cache or fallback to MongoDB."""
        if thread_id <= 0:
            return None
        cached = self._cache.get(thread_id)
        if cached is not None:
            return cached

        try:
            doc = await self.collection.find_one({"thread_id": thread_id})
            if not doc:
                return None
            clean_doc = {k: v for k, v in doc.items() if k != "_id"}
            record = ThreadSessionRecord.model_validate(clean_doc)
            self._cache[thread_id] = record
            return record
        except PyMongoError as exc:
            logger.warning(f"Error consultando MongoDB para thread_id={thread_id}: {exc}")
            return None

    async def touch_activity(self, thread_id: int) -> datetime | None:
        """Update last_activity_at in cache and MongoDB for an existing thread."""
        now = datetime.now(timezone.utc)
        cached = self._cache.get(thread_id)
        if cached is not None:
            self._cache[thread_id] = cached.model_copy(update={"last_activity_at": now})

        try:
            await self.collection.update_one(
                {"thread_id": thread_id},
                {"$set": {"last_activity_at": now}},
            )
            return now
        except PyMongoError as exc:
            logger.warning(f"No se pudo actualizar last_activity_at para thread_id={thread_id}: {exc}")
            return now if cached is not None else None

    def close(self) -> None:
        """Close the underlying Motor client if owned by this store."""
        if self._owns_client and self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
