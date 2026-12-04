"""Unit tests for MongoPersistenceService (1:1 active sheet, window truncation, reset, and PyMongoError degradation)."""

from __future__ import annotations

from typing import Any

import pytest
from pymongo.errors import PyMongoError

from dmai_agent.persistence.mongo_store import MongoPersistenceService
from dmai_agent.persistence.schemas import CharacterSheet


class FakeAsyncCollection:
    """In-memory async MongoDB collection double supporting find_one, update_one, update_many, insert_one."""

    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []
        self.indexes: list[dict[str, Any]] = []
        self.fail_with: Exception | None = None

    def _check_fail(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with

    async def create_index(self, keys: Any, **kwargs: Any) -> str:
        self._check_fail()
        self.indexes.append({"keys": keys, **kwargs})
        return kwargs.get("name", "idx")

    @staticmethod
    def _matches(doc: dict[str, Any], flt: dict[str, Any]) -> bool:
        return all(doc.get(k) == v for k, v in flt.items())

    async def find_one(self, flt: dict[str, Any]) -> dict[str, Any] | None:
        self._check_fail()
        for doc in self.docs:
            if self._matches(doc, flt):
                return dict(doc)
        return None

    async def update_one(self, flt: dict[str, Any], update: dict[str, Any], upsert: bool = False) -> None:
        self._check_fail()
        set_data = dict(update.get("$set", {}))
        for doc in self.docs:
            if self._matches(doc, flt):
                doc.update(set_data)
                return
        if upsert:
            new_doc = dict(flt)
            new_doc.update(set_data)
            self.docs.append(new_doc)

    async def update_many(self, flt: dict[str, Any], update: dict[str, Any]) -> None:
        self._check_fail()
        set_data = dict(update.get("$set", {}))
        for doc in self.docs:
            if self._matches(doc, flt):
                doc.update(set_data)

    async def insert_one(self, doc: dict[str, Any]) -> None:
        self._check_fail()
        # Enforce 1:1 partial unique constraint on (session_key, status=="active")
        if doc.get("status") == "active":
            for existing in self.docs:
                if existing.get("session_key") == doc.get("session_key") and existing.get("status") == "active":
                    raise PyMongoError("Duplicate active character sheet for session_key")
        self.docs.append(dict(doc))


class FakeMotorAdmin:
    def __init__(self, parent: FakeMotorClient) -> None:
        self.parent = parent

    async def command(self, cmd: str) -> dict[str, int]:
        if self.parent.fail_with is not None:
            raise self.parent.fail_with
        return {"ok": 1}


class _FakeMotorDb:
    def __init__(self, parent: FakeMotorClient) -> None:
        self.parent = parent

    def __getitem__(self, col_name: str) -> Any:
        return self.parent._get_or_create_collection(col_name)


class FakeMotorClient:
    def __init__(self) -> None:
        from tests.conftest import FakeAsyncMongoCollection

        self._col_cls = FakeAsyncMongoCollection
        self.collections: dict[str, Any] = {
            "character_sessions": FakeAsyncCollection(),
            "characters": FakeAsyncCollection(),
        }
        self.fail_with: Exception | None = None
        self.admin = FakeMotorAdmin(self)
        self.closed = False
        self._db_view = _FakeMotorDb(self)

    def __getitem__(self, db_name: str) -> _FakeMotorDb:
        return self._db_view

    def _get_or_create_collection(self, col_name: str) -> Any:
        if col_name not in self.collections:
            col = self._col_cls()
            col.fail_with = self.fail_with
            self.collections[col_name] = col
        return self.collections[col_name]

    def set_failure(self, exc: Exception | None) -> None:
        self.fail_with = exc
        for col in self.collections.values():
            col.fail_with = exc

    def close(self) -> None:
        self.closed = True


@pytest.fixture()
def fake_mongo_service() -> tuple[MongoPersistenceService, FakeMotorClient]:
    client = FakeMotorClient()
    service = MongoPersistenceService(client=client)
    return service, client


@pytest.mark.asyncio
async def test_mongo_store_persists_1_to_1_sheet_and_truncates_recent_messages_window(
    fake_mongo_service: tuple[MongoPersistenceService, FakeMotorClient],
) -> None:
    service, _ = fake_mongo_service
    assert await service.ensure_indexes() is True

    session_key = "discord:thread:abc-123"
    sheet = CharacterSheet(session_key=session_key, raza_linaje="Enano", profesion="Herrería")

    for i in range(4):
        ok = await service.save_turn(
            session_key=session_key,
            user_query=f"Consulta {i}",
            assistant_response=f"Respuesta {i}",
            sources=["manual.md :: Seccion 1"],
            character_sheet=sheet,
            window=2,  # window=2 turns -> max 4 messages
        )
        assert ok is True

    messages, loaded_sheet, pending_reset, available = await service.load_session_context(
        session_key=session_key,
        window=2,
    )
    assert available is True
    assert pending_reset is False
    assert len(messages) == 4
    assert messages[0].content == "Consulta 2"
    assert messages[-1].content == "Respuesta 3"
    assert loaded_sheet is not None
    assert loaded_sheet.raza_linaje == "Enano"
    assert loaded_sheet.profesion == "Herrería"


@pytest.mark.asyncio
async def test_mongo_store_archives_previous_sheet_on_reset_maintaining_1_to_1_active(
    fake_mongo_service: tuple[MongoPersistenceService, FakeMotorClient],
) -> None:
    service, client = fake_mongo_service
    session_key = "discord:dm:player-7"
    first_sheet = CharacterSheet(session_key=session_key, raza_linaje="Elfo de la Noche")

    await service.save_turn(
        session_key=session_key,
        user_query="Elijo raza Elfo de la Noche",
        assistant_response="Raza guardada.",
        sources=[],
        character_sheet=first_sheet,
    )

    new_sheet = await service.archive_and_reset_character(session_key)
    assert new_sheet is not None
    assert new_sheet.character_id != first_sheet.character_id
    assert new_sheet.status == "active"
    assert new_sheet.raza_linaje is None

    all_char_docs = client.collections["characters"].docs
    active_docs = [d for d in all_char_docs if d["status"] == "active"]
    archived_docs = [d for d in all_char_docs if d["status"] == "archived"]
    assert len(active_docs) == 1
    assert len(archived_docs) == 1
    assert archived_docs[0]["character_id"] == first_sheet.character_id


@pytest.mark.asyncio
async def test_mongo_store_graceful_degradation_on_pymongo_error(
    fake_mongo_service: tuple[MongoPersistenceService, FakeMotorClient],
) -> None:
    service, client = fake_mongo_service
    client.set_failure(PyMongoError("Connection refused"))

    assert await service.ping() is False

    messages, sheet, pending, available = await service.load_session_context("admin:test-down")
    assert available is False
    assert messages == []
    assert sheet is None
    assert pending is False

    saved = await service.save_turn(
        session_key="admin:test-down",
        user_query="¿Cómo funciona la iniciativa?",
        assistant_response="Respuesta",
        sources=[],
        character_sheet=None,
    )
    assert saved is False


@pytest.mark.asyncio
async def test_mongo_store_isolates_sessions_excludes_users_and_reads_document_metadata(
    fake_mongo_service: tuple[MongoPersistenceService, FakeMotorClient],
) -> None:
    service, client = fake_mongo_service
    assert "users" in service.EXCLUDED_COLLECTIONS
    assert "users" not in service.ALLOWED_COLLECTIONS

    # Populate two distinct sessions and admin users collection
    await client["dmai_test"]["users"].insert_one({"username": "admin", "password_hash": "$2b$12$secret"})
    await client["dmai_test"]["documents"].insert_one(
        {
            "doc_id": "guia_combate",
            "fuente": "guia_combate.md",
            "tipo": "regla",
            "categoria": "combate",
            "internal_secret": "should_not_be_returned",
        }
    )

    sheet_a = CharacterSheet(session_key="discord:thread:sess-a", raza_linaje="Enano")
    sheet_b = CharacterSheet(session_key="discord:thread:sess-b", raza_linaje="Elfo")
    await service.save_turn(
        session_key="discord:thread:sess-a",
        user_query="Mensaje A",
        assistant_response="Respuesta A",
        sources=[],
        character_sheet=sheet_a,
    )
    await service.save_turn(
        session_key="discord:thread:sess-b",
        user_query="Mensaje B",
        assistant_response="Respuesta B",
        sources=[],
        character_sheet=sheet_b,
    )

    msgs_a, loaded_a, _, ok_a = await service.load_session_context("discord:thread:sess-a")
    assert ok_a is True
    assert loaded_a is not None and loaded_a.raza_linaje == "Enano"
    assert all("B" not in m.content for m in msgs_a)

    catalog, ok_cat = await service.list_document_metadata()
    assert ok_cat is True
    assert len(catalog) == 1
    assert catalog[0]["doc_id"] == "guia_combate"
    assert "internal_secret" not in catalog[0]

    with pytest.raises(ValueError):
        await service.load_session_context("invalid:session:key")
