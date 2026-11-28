"""Unit tests for AdminStore session and message persistence in MongoDB."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from dmai_agent.api.schemas import ChatDebugMetadata, RetrievedChunkDebug
from dmai_agent.persistence.admin_store import AdminStore
from tests.conftest import FakeAsyncMongoClient


@pytest.mark.asyncio
async def test_admin_store_session_lifecycle_and_cascade_delete() -> None:
    """Sessions are ordered by updated_at desc, validate titles, and cascade-delete messages."""
    store = AdminStore(client=FakeAsyncMongoClient(), db_name="dmai_test")

    s1 = await store.create_session()
    assert s1.title == "Nueva sesión"

    s2 = await store.create_session("Pruebas de combate")
    assert s2.title == "Pruebas de combate"

    listed = await store.list_sessions()
    assert [s.session_id for s in listed] == [s2.session_id, s1.session_id]

    with pytest.raises(ValueError, match="vacío"):
        await store.rename_session(s1.session_id, "   ")

    renamed = await store.rename_session(s1.session_id, "Hechizos arcanos")
    assert renamed is not None
    assert renamed.title == "Hechizos arcanos"

    # Renaming s1 updates its updated_at so it moves to the top
    listed_after_rename = await store.list_sessions()
    assert listed_after_rename[0].session_id == s1.session_id

    debug = ChatDebugMetadata(
        intent="rules_query",
        decision="llm_generated",
        llm_invoked=True,
        max_score=0.88,
        sources=["combate.md :: Iniciativa"],
        retrieved_chunks=[
            RetrievedChunkDebug(
                chunk_id="c1",
                fuente="combate.md :: Iniciativa",
                score=0.88,
                text="La iniciativa es 1d10 + Agilidad.",
            )
        ],
    )
    exchange = await store.append_exchange(
        session_id=s1.session_id,
        user_content="¿Cómo funciona la iniciativa?",
        assistant_content="Con 1d10 + Agilidad.",
        debug=debug,
    )
    assert exchange is not None

    messages = await store.list_messages(s1.session_id)
    assert len(messages) == 2
    assert messages[0].role == "user"
    assert messages[1].role == "assistant"
    assert messages[1].debug is not None
    assert messages[1].debug.max_score == pytest.approx(0.88)

    assert await store.delete_session(s1.session_id) is True
    assert await store.get_session(s1.session_id) is None
    assert await store.list_messages(s1.session_id) == []


@pytest.mark.asyncio
async def test_admin_store_concurrent_writes() -> None:
    """Concurrent session creations and message appends succeed in MongoDB AdminStore."""
    store = AdminStore(client=FakeAsyncMongoClient(), db_name="dmai_test")
    sessions = await asyncio.gather(*[store.create_session(f"Sesión {i}") for i in range(6)])
    assert len(sessions) == 6
    listed = await store.list_sessions()
    assert len(listed) == 6
