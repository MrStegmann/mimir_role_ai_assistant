"""MongoDB persistence repository for Backoffice users, chat sessions, and messages."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from loguru import logger
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import PyMongoError

from dmai_agent.api.schemas import AdminChatMessage, AdminSession, ChatDebugMetadata
from dmai_agent.concurrency.write_serializer import WriteSerializer


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_title(title: str | None, *, default: str | None = None) -> str:
    if title is None:
        if default is not None:
            return default
        raise ValueError("El título de la sesión no puede estar vacío.")
    cleaned = title.strip()
    if not cleaned:
        raise ValueError("El título de la sesión no puede estar vacío.")
    if len(cleaned) > 120:
        raise ValueError("El título de la sesión no puede superar 120 caracteres.")
    return cleaned


class AdminStore:
    """Async MongoDB repository over 'users', 'sessions', and 'messages' collections via motor."""

    def __init__(
        self,
        uri: str | None = None,
        db_name: str | None = None,
        client: Any | None = None,
        server_selection_timeout_ms: int = 5000,
        write_serializer: WriteSerializer | None = None,
    ) -> None:
        if client is None and (not uri or not uri.strip()):
            raise ValueError("MONGO_URI es obligatorio cuando no se inyecta un cliente MongoDB.")
        resolved_db = (db_name or "dmai_characters").strip() or "dmai_characters"
        self.uri = (uri or "").strip()
        self.db_name = resolved_db
        self.write_serializer = write_serializer or WriteSerializer()
        self._owns_client = client is None
        self._client = client or AsyncIOMotorClient(
            self.uri,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
            connectTimeoutMS=server_selection_timeout_ms,
        )
        self._db = self._client[resolved_db]
        self.users_col = self._db["users"]
        self.sessions_col = self._db["sessions"]
        self.messages_col = self._db["messages"]
        self._indexes_ensured = False

    async def ensure_indexes(self) -> bool:
        """Idempotently ensure indexes on MongoDB 'users', 'sessions', and 'messages' collections."""
        try:
            await self.users_col.create_index(
                [("username", ASCENDING)],
                unique=True,
                name="uq_admin_username",
            )
            await self.sessions_col.create_index(
                [("session_id", ASCENDING)],
                unique=True,
                name="uq_admin_session_id",
            )
            await self.sessions_col.create_index(
                [("updated_at", DESCENDING)],
                name="idx_admin_sessions_updated_at",
            )
            await self.messages_col.create_index(
                [("message_id", ASCENDING)],
                unique=True,
                name="uq_admin_message_id",
            )
            await self.messages_col.create_index(
                [("session_id", ASCENDING), ("created_at", ASCENDING)],
                name="idx_admin_msg_session",
            )
            self._indexes_ensured = True
            return True
        except PyMongoError as exc:
            logger.warning(f"No se pudieron crear índices administrativos en MongoDB: {exc}")
            return False

    # ------------------------------------------------------------------
    # Users collection (single admin account synced from .env)
    # ------------------------------------------------------------------
    async def upsert_admin_user(self, username: str, password_hash: str) -> dict[str, Any]:
        """Synchronize the single admin user record in MongoDB 'users' collection."""
        cleaned_user = username.strip()
        if not cleaned_user:
            raise ValueError("ADMIN_USERNAME no puede estar vacío.")
        now = _utcnow()
        payload = {
            "username": cleaned_user,
            "password_hash": password_hash,
            "updated_at": now,
        }
        try:
            async with self.write_serializer.write():
                await self.users_col.delete_many({})
                await self.users_col.update_one(
                    {"username": cleaned_user},
                    {"$set": payload},
                    upsert=True,
                )
        except PyMongoError as exc:
            logger.warning(f"No se pudo sincronizar usuario admin en MongoDB 'users': {exc}")
        return payload

    async def get_admin_user(self, username: str) -> dict[str, Any] | None:
        """Fetch admin user record by username from MongoDB 'users' collection."""
        try:
            found = await self.users_col.find_one({"username": username})
            if not found:
                return None
            return {k: v for k, v in found.items() if k != "_id"}
        except PyMongoError as exc:
            logger.warning(f"Error de MongoDB al consultar usuario admin '{username}': {exc}")
            return None

    # ------------------------------------------------------------------
    # Sessions collection
    # ------------------------------------------------------------------
    async def create_session(self, title: str | None = None) -> AdminSession:
        """Create a new persistent Backoffice chat session in MongoDB 'sessions'."""
        normalized_title = _normalize_title(title, default="Nueva sesión")
        now = _utcnow()
        session = AdminSession(
            session_id=str(uuid4()),
            title=normalized_title,
            created_at=now,
            updated_at=now,
        )
        async with self.write_serializer.write():
            await self.sessions_col.insert_one(session.model_dump(mode="python"))
        return session

    async def list_sessions(self) -> list[AdminSession]:
        """List all Backoffice chat sessions ordered by updated_at descending."""
        cursor = self.sessions_col.find({}).sort("updated_at", DESCENDING)
        sessions: list[AdminSession] = []
        async for row in cursor:
            clean = {k: v for k, v in row.items() if k != "_id"}
            sessions.append(AdminSession.model_validate(clean))
        return sorted(sessions, key=lambda s: s.updated_at, reverse=True)

    async def get_session(self, session_id: str) -> AdminSession | None:
        """Fetch a single Backoffice chat session by session_id."""
        found = await self.sessions_col.find_one({"session_id": session_id})
        if not found:
            return None
        clean = {k: v for k, v in found.items() if k != "_id"}
        return AdminSession.model_validate(clean)

    async def rename_session(self, session_id: str, title: str) -> AdminSession | None:
        """Rename a Backoffice chat session and refresh updated_at."""
        normalized_title = _normalize_title(title)
        now = _utcnow()
        async with self.write_serializer.write():
            found = await self.sessions_col.find_one({"session_id": session_id})
            if not found:
                return None
            clean = {k: v for k, v in found.items() if k != "_id"}
            updated = AdminSession.model_validate(
                {
                    **clean,
                    "title": normalized_title,
                    "updated_at": now,
                }
            )
            await self.sessions_col.update_one(
                {"session_id": session_id},
                {"$set": updated.model_dump(mode="python")},
            )
            return updated

    async def delete_session(self, session_id: str) -> bool:
        """Delete a Backoffice chat session and cascade-delete all its messages."""
        async with self.write_serializer.write():
            res = await self.sessions_col.delete_one({"session_id": session_id})
            if getattr(res, "deleted_count", 0) == 0:
                return False
            await self.messages_col.delete_many({"session_id": session_id})
            return True

    # ------------------------------------------------------------------
    # Messages collection
    # ------------------------------------------------------------------
    async def list_messages(self, session_id: str) -> list[AdminChatMessage]:
        """List all messages for a session ordered chronologically by created_at."""
        cursor = self.messages_col.find({"session_id": session_id}).sort("created_at", ASCENDING)
        messages: list[AdminChatMessage] = []
        async for row in cursor:
            clean = {k: v for k, v in row.items() if k != "_id"}
            messages.append(AdminChatMessage.model_validate(clean))
        return sorted(messages, key=lambda m: m.created_at)

    async def append_exchange(
        self,
        session_id: str,
        user_content: str,
        assistant_content: str,
        debug: ChatDebugMetadata | None = None,
    ) -> tuple[AdminSession, AdminChatMessage, AdminChatMessage] | None:
        """Append user + assistant messages in MongoDB 'messages' and update session.updated_at."""
        async with self.write_serializer.write():
            found = await self.sessions_col.find_one({"session_id": session_id})
            if not found:
                return None

            now_user = _utcnow()
            now_assistant = _utcnow()
            if now_assistant <= now_user:
                now_assistant = datetime.fromtimestamp(
                    now_user.timestamp() + 0.000001, tz=timezone.utc
                )

            user_msg = AdminChatMessage(
                message_id=str(uuid4()),
                session_id=session_id,
                role="user",
                content=user_content,
                created_at=now_user,
                debug=None,
            )
            assistant_msg = AdminChatMessage(
                message_id=str(uuid4()),
                session_id=session_id,
                role="assistant",
                content=assistant_content,
                created_at=now_assistant,
                debug=debug,
            )

            clean_session = {k: v for k, v in found.items() if k != "_id"}
            updated_session = AdminSession.model_validate(
                {
                    **clean_session,
                    "updated_at": now_assistant,
                }
            )

            await self.messages_col.insert_one(user_msg.model_dump(mode="python"))
            await self.messages_col.insert_one(assistant_msg.model_dump(mode="python"))
            await self.sessions_col.update_one(
                {"session_id": session_id},
                {"$set": updated_session.model_dump(mode="python")},
            )
            return updated_session, user_msg, assistant_msg

    def close(self) -> None:
        """Close owned AsyncIOMotorClient if created internally."""
        if self._owns_client and self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            finally:
                self._client = None
