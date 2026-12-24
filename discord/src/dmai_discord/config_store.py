"""MongoDB persistence and in-memory cache for dynamic Discord bot configuration (discord_bot_config collection)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pymongo import ASCENDING
from pymongo.errors import PyMongoError


def _ensure_utc(value: datetime) -> datetime:
    """Normalize naive datetimes as UTC and convert aware datetimes to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class BotConfigRecord(BaseModel):
    """Persistent initial configuration per Discord guild (configured via /set-channel and /set-rol)."""

    model_config = ConfigDict(extra="forbid")

    guild_id: int = Field(..., gt=0, description="ID del servidor de Discord (GUILD_ID).")
    channel_id: int | None = Field(
        default=None,
        gt=0,
        description="ID del único canal del servidor donde Mimir responderá.",
    )
    role_id: int | None = Field(
        default=None,
        gt=0,
        description="ID del rol requerido para hablar con Mimir en el servidor y por MD.",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Marca temporal UTC de la última actualización de configuración.",
    )
    updated_by_user_id: int | None = Field(
        default=None,
        gt=0,
        description="ID del administrador que actualizó la configuración por última vez.",
    )

    @field_validator("updated_at", mode="after")
    @classmethod
    def _normalize_updated_at(cls, value: datetime) -> datetime:
        return _ensure_utc(value)

    @property
    def is_configured(self) -> bool:
        """Return True only when both channel_id and role_id have been explicitly configured."""
        return self.channel_id is not None and self.role_id is not None


class BotConfigStore:
    """Manages discord_bot_config in MongoDB via Motor with an in-memory read-through cache."""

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
                raise ValueError("MONGODB_DB es obligatorio cuando no se inyecta una colección.")
            self._client = client or AsyncIOMotorClient(
                self.uri,
                serverSelectionTimeoutMS=server_selection_timeout_ms,
                connectTimeoutMS=server_selection_timeout_ms,
                tz_aware=True,
                tzinfo=timezone.utc,
            )
            self.collection = self._client[db_name]["discord_bot_config"]
        self._cache: dict[int, BotConfigRecord] = {}
        self._indexes_ensured = False

    async def ensure_indexes(self) -> bool:
        """Create uq_guild_id unique index on discord_bot_config."""
        try:
            await self.collection.create_index(
                [("guild_id", ASCENDING)],
                unique=True,
                name="uq_guild_id",
            )
            self._indexes_ensured = True
            return True
        except PyMongoError as exc:
            logger.warning(f"No se pudieron crear índices en discord_bot_config: {exc}")
            return False

    async def get_config(self, guild_id: int) -> BotConfigRecord | None:
        """Return BotConfigRecord from cache or MongoDB; returns None if not yet configured."""
        if guild_id <= 0:
            return None
        cached = self._cache.get(guild_id)
        if cached is not None:
            return cached

        try:
            doc = await self.collection.find_one({"guild_id": guild_id})
            if not doc:
                return None
            clean_doc = {k: v for k, v in doc.items() if k != "_id"}
            record = BotConfigRecord.model_validate(clean_doc)
            self._cache[guild_id] = record
            return record
        except PyMongoError as exc:
            logger.warning(f"Error consultando configuración en MongoDB para guild_id={guild_id}: {exc}")
            return None

    async def set_channel(
        self,
        guild_id: int,
        channel_id: int,
        updated_by_user_id: int | None = None,
    ) -> BotConfigRecord:
        """Persist the single allowed chat channel_id for guild_id."""
        existing = await self.get_config(guild_id)
        now = datetime.now(timezone.utc)
        record = BotConfigRecord(
            guild_id=guild_id,
            channel_id=channel_id,
            role_id=existing.role_id if existing is not None else None,
            updated_at=now,
            updated_by_user_id=updated_by_user_id,
        )
        self._cache[guild_id] = record
        try:
            await self.collection.update_one(
                {"guild_id": guild_id},
                {"$set": record.model_dump(mode="python")},
                upsert=True,
            )
        except PyMongoError as exc:
            logger.error(
                f"Error persistiendo channel_id en MongoDB para guild_id={guild_id}: {exc}"
            )
            raise
        return record

    async def set_role(
        self,
        guild_id: int,
        role_id: int,
        updated_by_user_id: int | None = None,
    ) -> BotConfigRecord:
        """Persist the required player role_id for guild_id (server chat and DMs)."""
        existing = await self.get_config(guild_id)
        now = datetime.now(timezone.utc)
        record = BotConfigRecord(
            guild_id=guild_id,
            channel_id=existing.channel_id if existing is not None else None,
            role_id=role_id,
            updated_at=now,
            updated_by_user_id=updated_by_user_id,
        )
        self._cache[guild_id] = record
        try:
            await self.collection.update_one(
                {"guild_id": guild_id},
                {"$set": record.model_dump(mode="python")},
                upsert=True,
            )
        except PyMongoError as exc:
            logger.error(
                f"Error persistiendo role_id en MongoDB para guild_id={guild_id}: {exc}"
            )
            raise
        return record

    def close(self) -> None:
        """Close the underlying Motor client if owned by this store."""
        if self._owns_client and self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
