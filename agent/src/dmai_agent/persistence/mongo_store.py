"""Async MongoDB persistence service for character sessions and 1:1 active character sheets with graceful degradation."""

from __future__ import annotations

from contextlib import AsyncExitStack
from datetime import datetime, timezone
from typing import Any

from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING
from pymongo.errors import PyMongoError

from dmai_agent.concurrency.write_serializer import WriteSerializer
from dmai_agent.persistence.schemas import (
    CharacterSession,
    CharacterSheet,
    ConversationTurn,
    derive_channel_type,
)


class MongoPersistenceService:
    """Manages 'character_sessions' and 'characters' in MongoDB with PyMongoError graceful fallback."""

    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        client: Any | None = None,
        server_selection_timeout_ms: int = 2000,
        write_serializer: WriteSerializer | None = None,
    ) -> None:
        if client is None and not uri:
            raise ValueError("MONGO_URI es obligatorio cuando no se inyecta un cliente MongoDB.")
        resolved_db_name = db_name or "default"
        self.uri = uri or ""
        self.db_name = resolved_db_name
        self.write_serializer = write_serializer or WriteSerializer()
        self._client = client or AsyncIOMotorClient(
            self.uri,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
            connectTimeoutMS=server_selection_timeout_ms,
        )
        self._db = self._client[resolved_db_name]
        self.sessions_col = self._db["character_sessions"]
        self.characters_col = self._db["characters"]
        self._indexes_ensured = False

    async def ping(self) -> bool:
        """Return True if MongoDB responds to ping, False otherwise."""
        try:
            await self._client.admin.command("ping")
            return True
        except Exception as exc:
            logger.warning(f"MongoDB ping falló (modo degradado stateless activo): {exc}")
            return False

    async def ensure_indexes(self) -> bool:
        """Create unique index on character_sessions.session_key and partial unique index on active characters."""
        try:
            await self.sessions_col.create_index(
                [("session_key", ASCENDING)],
                unique=True,
                name="uq_session_key",
            )
            await self.characters_col.create_index(
                [("session_key", ASCENDING), ("status", ASCENDING)],
                unique=True,
                partialFilterExpression={"status": "active"},
                name="uq_active_character_per_session",
            )
            self._indexes_ensured = True
            return True
        except PyMongoError as exc:
            logger.warning(f"No se pudieron crear índices en MongoDB (degradación con gracia): {exc}")
            return False

    async def get_active_character(self, session_key: str) -> tuple[CharacterSheet | None, bool]:
        """Return (active_character_sheet, persistence_available) for session_key."""
        try:
            doc = await self.characters_col.find_one({"session_key": session_key, "status": "active"})
            if not doc:
                return None, True
            clean_doc = {k: v for k, v in doc.items() if k != "_id"}
            return CharacterSheet.model_validate(clean_doc), True
        except PyMongoError as exc:
            logger.warning(f"Error de MongoDB al leer ficha activa para {session_key}: {exc}")
            return None, False

    async def load_session_context(
        self,
        session_key: str,
        window: int = 10,
    ) -> tuple[list[ConversationTurn], CharacterSheet | None, bool, bool]:
        """Return (recent_messages, active_character, pending_reset_confirmation, persistence_available)."""
        try:
            session_doc = await self.sessions_col.find_one({"session_key": session_key})
            char_doc = await self.characters_col.find_one({"session_key": session_key, "status": "active"})

            recent_messages: list[ConversationTurn] = []
            pending_reset = False

            if session_doc:
                raw_msgs = list(session_doc.get("recent_messages", []))
                max_msgs = max(window * 2, 2)
                for m in raw_msgs[-max_msgs:]:
                    recent_messages.append(ConversationTurn.model_validate(m))
                pending_reset = bool(session_doc.get("pending_reset_confirmation", False))

            active_character: CharacterSheet | None = None
            if char_doc:
                clean_char = {k: v for k, v in char_doc.items() if k != "_id"}
                active_character = CharacterSheet.model_validate(clean_char)

            return recent_messages, active_character, pending_reset, True
        except PyMongoError as exc:
            logger.warning(
                f"MongoDB no disponible en load_session_context ({session_key}); operando en modo stateless: {exc}"
            )
            return [], None, False, False

    async def save_turn(
        self,
        session_key: str,
        user_query: str,
        assistant_response: str,
        sources: list[str],
        character_sheet: CharacterSheet | None,
        pending_reset_confirmation: bool = False,
        window: int = 10,
    ) -> bool:
        """Persist conversation turn (truncated to window*2) and upsert 1:1 active CharacterSheet if provided."""
        try:
            async with self.write_serializer.write():
                now = datetime.now(timezone.utc)
                channel_type = derive_channel_type(session_key)

                user_turn = ConversationTurn(
                    role="user",
                    content=user_query,
                    timestamp=now,
                    sources=[],
                )
                assistant_turn = ConversationTurn(
                    role="assistant",
                    content=assistant_response,
                    timestamp=now,
                    sources=list(sources),
                )

                existing_session = await self.sessions_col.find_one({"session_key": session_key})
                existing_msgs: list[dict[str, Any]] = []
                created_at = now
                active_character_id: str | None = None

                if existing_session:
                    existing_msgs = list(existing_session.get("recent_messages", []))
                    created_at = existing_session.get("created_at", now)
                    active_character_id = existing_session.get("active_character_id")

                if character_sheet is not None:
                    character_sheet.session_key = session_key
                    character_sheet.status = "active"
                    character_sheet.updated_at = now
                    active_character_id = character_sheet.character_id

                    await self.characters_col.update_one(
                        {"session_key": session_key, "status": "active"},
                        {"$set": character_sheet.model_dump(mode="python")},
                        upsert=True,
                    )

                max_msgs = max(window * 2, 2)
                updated_msgs = (
                    existing_msgs
                    + [
                        user_turn.model_dump(mode="python"),
                        assistant_turn.model_dump(mode="python"),
                    ]
                )[-max_msgs:]

                session_model = CharacterSession(
                    session_key=session_key,
                    channel_type=channel_type,
                    recent_messages=[ConversationTurn.model_validate(m) for m in updated_msgs],
                    active_character_id=active_character_id,
                    pending_reset_confirmation=pending_reset_confirmation,
                    created_at=created_at,
                    updated_at=now,
                )

                await self.sessions_col.update_one(
                    {"session_key": session_key},
                    {"$set": session_model.model_dump(mode="python")},
                    upsert=True,
                )
                return True
        except PyMongoError as exc:
            logger.warning(
                f"MongoDB no disponible en save_turn ({session_key}); turno no persistido: {exc}"
            )
            return False

    async def archive_and_reset_character(self, session_key: str) -> CharacterSheet | None:
        """Archive current active CharacterSheet for session_key and create a fresh active sheet."""
        try:
            async with self.write_serializer.write():
                now = datetime.now(timezone.utc)
                await self.characters_col.update_many(
                    {"session_key": session_key, "status": "active"},
                    {"$set": {"status": "archived", "updated_at": now}},
                )
                new_sheet = CharacterSheet(
                    session_key=session_key,
                    status="active",
                    created_at=now,
                    updated_at=now,
                )
                await self.characters_col.insert_one(new_sheet.model_dump(mode="python"))
                await self.sessions_col.update_one(
                    {"session_key": session_key},
                    {
                        "$set": {
                            "active_character_id": new_sheet.character_id,
                            "pending_reset_confirmation": False,
                            "updated_at": now,
                        }
                    },
                )
                return new_sheet
        except PyMongoError as exc:
            logger.warning(f"Error de MongoDB en archive_and_reset_character ({session_key}): {exc}")
            return None

    def close(self) -> None:
        """Close underlying motor client."""
        try:
            self._client.close()
        except Exception:
            pass
