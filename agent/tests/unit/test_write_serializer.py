"""Unit tests for WriteSerializer with 100 concurrent writes over in-memory MongoDB doubles without data loss (T007)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from dmai_agent.concurrency.write_serializer import WriteSerializer
from dmai_agent.persistence.admin_store import AdminStore
from dmai_agent.persistence.mongo_store import MongoPersistenceService
from dmai_agent.persistence.schemas import CharacterSheet
from dmai_agent.rag.document_registry import DocumentRegistry
from dmai_agent.rag.schemas import DocumentRecord
from tests.conftest import FakeAsyncMongoClient, FakeAsyncMongoCollection


class RaceProneAsyncCollection(FakeAsyncMongoCollection):
    """Collection double that yields the event loop between read and write to expose unsynchronized races."""

    async def find_one(self, flt: dict[str, Any] | None = None) -> dict[str, Any] | None:
        res = await super().find_one(flt)
        await asyncio.sleep(0)
        return res

    async def update_one(
        self,
        flt: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
    ) -> Any:
        await asyncio.sleep(0)
        return await super().update_one(flt, update, upsert=upsert)


async def test_write_serializer_100_concurrent_saves_without_data_loss() -> None:
    """100 concurrent writes through MongoPersistenceService and DocumentRegistry share WriteSerializer without lost updates (SC-002)."""
    serializer = WriteSerializer()
    fake_client = FakeAsyncMongoClient()
    db = fake_client["dmai_test"]
    db.collections["character_sessions"] = RaceProneAsyncCollection()
    db.collections["characters"] = RaceProneAsyncCollection()
    db.collections["documents"] = RaceProneAsyncCollection()

    persistence = MongoPersistenceService(
        uri="mongodb://localhost:27017",
        db_name="dmai_test",
        client=fake_client,
        write_serializer=serializer,
    )
    registry = DocumentRegistry(
        uri="mongodb://localhost:27017",
        db_name="dmai_test",
        client=fake_client,
        write_serializer=serializer,
    )
    admin_store = AdminStore(
        uri="mongodb://localhost:27017",
        db_name="dmai_test",
        client=fake_client,
        write_serializer=serializer,
    )

    await persistence.ensure_indexes()
    await registry.ensure_indexes()
    await admin_store.ensure_indexes()

    # 1. 100 concurrent turns persisted on the same session (window=100 so all 200 messages fit)
    async def save_one_turn(i: int) -> bool:
        return await persistence.save_turn(
            session_key="discord:dm:777",
            user_query=f"pregunta-{i}",
            assistant_response=f"respuesta-{i}",
            sources=[f"doc_{i}.md"],
            character_sheet=CharacterSheet(
                session_key="discord:dm:777",
                name=f"Heroe-{i}",
            ),
            window=100,
        )

    results = await asyncio.gather(*(save_one_turn(i) for i in range(100)))
    assert all(results)

    history, sheet, _, ok = await persistence.load_session_context("discord:dm:777", window=100)
    assert ok is True
    assert len(history) == 200
    user_queries = {turn.content for turn in history if turn.role == "user"}
    assert user_queries == {f"pregunta-{i}" for i in range(100)}
    assert sheet is not None

    # 2. 100 concurrent document upserts in DocumentRegistry
    now = datetime.now(timezone.utc)

    async def upsert_doc(i: int) -> None:
        rec = DocumentRecord(
            doc_id=f"doc_item_{i:03d}",
            filename=f"doc_item_{i:03d}.md",
            file_type="md",
            status="indexed",
            chunk_count=i + 1,
            updated_at=now,
        )
        await registry.upsert_record(rec)

    await asyncio.gather(*(upsert_doc(i) for i in range(100)))
    all_docs = await registry.list_records()
    assert len(all_docs) == 100

    # 3. Concurrent admin user upserts leave exactly 1 valid user record
    await asyncio.gather(
        *(admin_store.upsert_admin_user("admin", f"hash_{i}") for i in range(20))
    )
    admin_user = await admin_store.get_admin_user("admin")
    assert admin_user is not None
    assert admin_user["username"] == "admin"
    assert len(db.collections["users"].docs) == 1
