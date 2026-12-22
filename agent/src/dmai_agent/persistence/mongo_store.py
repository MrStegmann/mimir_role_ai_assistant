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
    SESSION_KEY_PATTERN,
    Campaign,
    CharacterSession,
    CharacterSheet,
    ConversationTurn,
    HistorySearchResult,
    PendingDisambiguation,
    SavedNote,
    SessionSummary,
    derive_channel_type,
)

_UNSET: Any = object()


class MongoPersistenceService:
    """Manages 'character_sessions', 'characters', and read-only 'documents' metadata in MongoDB with PyMongoError fallback.

    Strictly isolates session reads/writes by session_key and explicitly excludes 'users' and foreign sessions.
    """

    ALLOWED_COLLECTIONS = frozenset(
        {
            "character_sessions",
            "characters",
            "documents",
            "session_summaries",
            "campaigns",
            "saved_notes",
        }
    )
    EXCLUDED_COLLECTIONS = frozenset({"users"})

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
        self.documents_col = self._db["documents"]
        self.summaries_col = self._db["session_summaries"]
        self.campaigns_col = self._db["campaigns"]
        self.notes_col = self._db["saved_notes"]
        self._indexes_ensured = False

    @staticmethod
    def _validate_session_key(session_key: str) -> str:
        cleaned = session_key.strip() if isinstance(session_key, str) else ""
        if not SESSION_KEY_PATTERN.match(cleaned):
            raise ValueError(f"session_key '{session_key}' inválido para acceso aislado en MongoDB.")
        return cleaned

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
        """Return (active_character_sheet, persistence_available) strictly scoped to session_key."""
        scoped_key = self._validate_session_key(session_key)
        try:
            doc = await self.characters_col.find_one({"session_key": scoped_key, "status": "active"})
            if not doc:
                return None, True
            clean_doc = {k: v for k, v in doc.items() if k != "_id"}
            sheet = CharacterSheet.model_validate(clean_doc)
            if sheet.session_key != scoped_key:
                return None, True
            return sheet, True
        except PyMongoError as exc:
            logger.warning(f"Error de MongoDB al leer ficha activa para {scoped_key}: {exc}")
            return None, False

    async def list_document_metadata(self, limit: int = 50) -> tuple[list[dict[str, str]], bool]:
        """Read-only non-sensitive manual document metadata (doc_id, fuente, tipo, categoria) from 'documents'."""
        try:
            cursor = self.documents_col.find(
                {},
                {"_id": 0, "doc_id": 1, "fuente": 1, "tipo": 1, "categoria": 1},
            )
            if hasattr(cursor, "to_list"):
                raw_docs = await cursor.to_list(length=limit)
            else:
                raw_docs = list(cursor)[:limit]

            catalog: list[dict[str, str]] = []
            for item in raw_docs:
                if not isinstance(item, dict):
                    continue
                entry = {
                    key: str(item[key]).strip()
                    for key in ("doc_id", "fuente", "tipo", "categoria")
                    if item.get(key) is not None and str(item[key]).strip()
                }
                if entry:
                    catalog.append(entry)
            return catalog, True
        except PyMongoError as exc:
            logger.warning(f"MongoDB no disponible al consultar metadatos de documents: {exc}")
            return [], False

    async def load_session_context(
        self,
        session_key: str,
        window: int = 10,
    ) -> tuple[list[ConversationTurn], CharacterSheet | None, bool, bool]:
        """Return (recent_messages, active_character, pending_reset_confirmation, persistence_available) strictly for session_key."""
        scoped_key = self._validate_session_key(session_key)
        try:
            session_doc = await self.sessions_col.find_one({"session_key": scoped_key})
            char_doc = await self.characters_col.find_one({"session_key": scoped_key, "status": "active"})

            recent_messages: list[ConversationTurn] = []
            pending_reset = False

            if session_doc and session_doc.get("session_key", scoped_key) == scoped_key:
                raw_msgs = list(session_doc.get("recent_messages", []))
                max_msgs = max(window * 2, 2)
                for m in raw_msgs[-max_msgs:]:
                    recent_messages.append(ConversationTurn.model_validate(m))
                pending_reset = bool(session_doc.get("pending_reset_confirmation", False))

            active_character: CharacterSheet | None = None
            if char_doc and char_doc.get("session_key", scoped_key) == scoped_key:
                clean_char = {k: v for k, v in char_doc.items() if k != "_id"}
                active_character = CharacterSheet.model_validate(clean_char)

            return recent_messages, active_character, pending_reset, True
        except PyMongoError as exc:
            logger.warning(
                f"MongoDB no disponible en load_session_context ({scoped_key}); operando en modo stateless: {exc}"
            )
            return [], None, False, False

    async def get_pending_disambiguation(
        self,
        session_key: str,
    ) -> tuple[PendingDisambiguation | None, bool]:
        """Return (pending_disambiguation, persistence_available) strictly scoped to session_key."""
        scoped_key = self._validate_session_key(session_key)
        try:
            session_doc = await self.sessions_col.find_one({"session_key": scoped_key})
            if not session_doc or session_doc.get("session_key", scoped_key) != scoped_key:
                return None, True
            raw_pending = session_doc.get("pending_disambiguation")
            if raw_pending is None:
                return None, True
            try:
                pending = PendingDisambiguation.model_validate(raw_pending)
            except Exception as exc:
                logger.warning(
                    f"Estado pending_disambiguation inválido en sesión {scoped_key}; se ignora: {exc}"
                )
                return None, True
            return pending, True
        except PyMongoError as exc:
            logger.warning(
                f"MongoDB no disponible en get_pending_disambiguation ({scoped_key}): {exc}"
            )
            return None, False

    async def save_turn(
        self,
        session_key: str,
        user_query: str,
        assistant_response: str,
        sources: list[str],
        character_sheet: CharacterSheet | None,
        pending_reset_confirmation: bool = False,
        window: int = 10,
        pending_disambiguation: Any = _UNSET,
    ) -> bool:
        """Persist conversation turn (truncated to window*2) and upsert 1:1 active CharacterSheet if provided."""
        session_key = self._validate_session_key(session_key)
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
                resolved_pending_disambiguation: PendingDisambiguation | None = None

                if existing_session:
                    existing_msgs = list(existing_session.get("recent_messages", []))
                    created_at = existing_session.get("created_at", now)
                    active_character_id = existing_session.get("active_character_id")
                    if pending_disambiguation is _UNSET:
                        raw_existing_pending = existing_session.get("pending_disambiguation")
                        if raw_existing_pending is not None:
                            try:
                                resolved_pending_disambiguation = PendingDisambiguation.model_validate(
                                    raw_existing_pending
                                )
                            except Exception:
                                resolved_pending_disambiguation = None
                    else:
                        resolved_pending_disambiguation = pending_disambiguation
                elif pending_disambiguation is not _UNSET:
                    resolved_pending_disambiguation = pending_disambiguation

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
                    pending_disambiguation=resolved_pending_disambiguation,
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
        session_key = self._validate_session_key(session_key)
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
                            "pending_disambiguation": None,
                            "updated_at": now,
                        }
                    },
                )
                return new_sheet
        except PyMongoError as exc:
            logger.warning(f"Error de MongoDB en archive_and_reset_character ({session_key}): {exc}")
            return None

    async def get_session_summary(self, session_key: str) -> SessionSummary | None:
        """Retrieve persisted ~8k context summary for a single isolated session_key."""
        validated = self._validate_session_key(session_key)
        try:
            doc = await self.summaries_col.find_one({"session_key": validated})
            if not doc:
                return None
            clean = {k: v for k, v in doc.items() if k != "_id"}
            return SessionSummary.model_validate(clean)
        except PyMongoError as exc:
            logger.warning(f"Error de MongoDB en get_session_summary ({validated}): {exc}")
            return None

    async def upsert_session_summary(
        self,
        session_key: str,
        *,
        summary_text: str,
        active_topic: str | None = None,
        summarized_turn_count: int = 0,
    ) -> SessionSummary | None:
        """Persist or update the compact summary for ~8k context management."""
        validated = self._validate_session_key(session_key)
        summary = SessionSummary(
            session_key=validated,
            active_topic=active_topic,
            summary_text=summary_text.strip(),
            summarized_turn_count=max(0, summarized_turn_count),
            updated_at=datetime.now(timezone.utc),
        )
        try:
            async with self.write_serializer.write():
                await self.summaries_col.update_one(
                    {"session_key": validated},
                    {"$set": summary.model_dump(mode="python")},
                    upsert=True,
                )
            return summary
        except PyMongoError as exc:
            logger.warning(f"Error de MongoDB en upsert_session_summary ({validated}): {exc}")
            return None

    async def search_session_history(
        self,
        session_key: str,
        query: str,
        *,
        limit: int = 5,
    ) -> HistorySearchResult:
        """Search conversation turns strictly within the caller's session_key."""
        validated = self._validate_session_key(session_key)
        cleaned_query = (query or "").strip().lower()
        tokens = [t for t in cleaned_query.split() if len(t) >= 2]
        try:
            doc = await self.sessions_col.find_one({"session_key": validated})
            if not doc:
                return HistorySearchResult(session_key=validated, query=query, matches=[], total_searched=0)
            clean = {k: v for k, v in doc.items() if k != "_id"}
            session = CharacterSession.model_validate(clean)
            turns = list(session.recent_messages)
            if not tokens:
                matched = turns[-max(1, min(limit, 20)) :]
            else:
                scored: list[tuple[int, int, ConversationTurn]] = []
                for idx, turn in enumerate(turns):
                    low = turn.content.lower()
                    hits = sum(1 for tok in tokens if tok in low)
                    if hits > 0:
                        scored.append((hits, idx, turn))
                scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
                matched = [item[2] for item in scored[: max(1, min(limit, 20))]]
            return HistorySearchResult(
                session_key=validated,
                query=query,
                matches=matched,
                total_searched=len(turns),
            )
        except PyMongoError as exc:
            logger.warning(f"Error de MongoDB en search_session_history ({validated}): {exc}")
            return HistorySearchResult(session_key=validated, query=query, matches=[], total_searched=0)

    async def create_campaign(self, campaign: Campaign) -> Campaign:
        """Persist a new campaign strictly owned by owner_user_id."""
        self._validate_session_key(campaign.session_key)
        async with self.write_serializer.write():
            await self.campaigns_col.insert_one(campaign.model_dump(mode="python"))
        return campaign

    async def list_campaigns(
        self,
        *,
        owner_user_id: str,
        session_key: str | None = None,
    ) -> list[Campaign]:
        """List campaigns belonging exclusively to owner_user_id (and optional session_key)."""
        filt: dict[str, Any] = {"owner_user_id": owner_user_id.strip()}
        if session_key is not None:
            filt["session_key"] = self._validate_session_key(session_key)
        cursor = self.campaigns_col.find(filt).sort("updated_at", -1)
        docs = await cursor.to_list(length=50)
        return [Campaign.model_validate({k: v for k, v in d.items() if k != "_id"}) for d in docs]

    async def update_campaign(
        self,
        campaign_id: str,
        *,
        owner_user_id: str,
        title: str | None = None,
        description: str | None = None,
        status: str | None = None,
    ) -> Campaign | None:
        """Update a campaign only if owned by owner_user_id; raises PermissionError on foreign access."""
        existing = await self.campaigns_col.find_one({"campaign_id": campaign_id})
        if not existing:
            return None
        current = Campaign.model_validate({k: v for k, v in existing.items() if k != "_id"})
        if current.owner_user_id != owner_user_id.strip():
            raise PermissionError("Acceso denegado: la campaña pertenece a otro usuario.")
        updates: dict[str, Any] = {"updated_at": datetime.now(timezone.utc)}
        if title is not None:
            updates["title"] = title.strip()
        if description is not None:
            updates["description"] = description.strip()
        if status is not None:
            updates["status"] = status
        async with self.write_serializer.write():
            await self.campaigns_col.update_one({"campaign_id": campaign_id}, {"$set": updates})
        updated = await self.campaigns_col.find_one({"campaign_id": campaign_id})
        return Campaign.model_validate({k: v for k, v in updated.items() if k != "_id"}) if updated else None

    async def create_note(self, note: SavedNote) -> SavedNote:
        """Persist a new player note strictly owned by owner_user_id."""
        self._validate_session_key(note.session_key)
        async with self.write_serializer.write():
            await self.notes_col.insert_one(note.model_dump(mode="python"))
        return note

    async def list_notes(
        self,
        *,
        owner_user_id: str,
        session_key: str | None = None,
        query: str | None = None,
    ) -> list[SavedNote]:
        """List or search saved notes belonging exclusively to owner_user_id."""
        filt: dict[str, Any] = {"owner_user_id": owner_user_id.strip()}
        if session_key is not None:
            filt["session_key"] = self._validate_session_key(session_key)
        cursor = self.notes_col.find(filt).sort("updated_at", -1)
        docs = await cursor.to_list(length=100)
        notes = [SavedNote.model_validate({k: v for k, v in d.items() if k != "_id"}) for d in docs]
        if query and query.strip():
            q = query.strip().lower()
            notes = [
                n
                for n in notes
                if q in n.title.lower()
                or q in n.content.lower()
                or any(q in tag.lower() for tag in n.tags)
            ]
        return notes

    def close(self) -> None:
        """Close underlying motor client."""
        try:
            self._client.close()
        except Exception:
            pass
