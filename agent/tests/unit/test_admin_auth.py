"""Unit tests for AdminAuthService, bcrypt password verification, JWT issuance/expiration, and MongoDB users sync."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import jwt
import pytest
from fastapi import HTTPException

from dmai_agent.api.admin_auth import AdminAuthService
from dmai_agent.config import Settings
from dmai_agent.persistence.admin_store import AdminStore
from tests.conftest import FakeAsyncMongoClient


_TEST_BCRYPT_HASH = "$2b$12$" + ("a" * 53)


def _make_settings(
    tmp_path: Path,
    *,
    password_hash: str = _TEST_BCRYPT_HASH,
    expire_minutes: int = 480,
) -> Settings:
    return Settings(
        qdrant_uri="http://localhost:6333",
        qdrant_collection="dmai_manual",
        manual_dir=tmp_path / "manual",
        embedding_model_name="BAAI/bge-m3",
        embedding_device="cpu",
        chunk_max_chars=1800,
        rag_top_k=5,
        rag_score_threshold=0.015,
        qdrant_upsert_batch_size=64,
        ollama_base_url="http://localhost:11434",
        ollama_model="test-ollama-model",
        mongo_uri="mongodb://localhost:27017",
        mongodb_agent_db="dmai_agent",
        session_history_window=10,
        agent_service_token="unit-test-service-token-at-least-32-chars",
        admin_username="admin",
        admin_password_hash=password_hash,
        jwt_secret="unit-test-super-secret-key-at-least-32-chars",
        jwt_expire_minutes=expire_minutes,
        cookie_secure=False,
    )


@pytest.mark.asyncio
async def test_sync_and_authenticate_single_admin(tmp_path: Path) -> None:
    """AdminAuthService syncs hashed credentials into MongoDB 'users' and issues valid HS256 JWTs."""
    bootstrap_auth = AdminAuthService(_make_settings(tmp_path))
    pw_hash = bootstrap_auth.hash_password("DragonMaster!2026")
    settings = _make_settings(tmp_path, password_hash=pw_hash)

    auth = AdminAuthService(settings)
    store = AdminStore(client=FakeAsyncMongoClient(), db_name=settings.mongodb_agent_db)
    await auth.sync_admin_user(store)

    stored = await store.get_admin_user("admin")
    assert stored is not None
    assert stored["username"] == "admin"
    assert stored["password_hash"] == pw_hash

    assert await auth.authenticate("admin", "wrong-password", store) is None
    assert await auth.authenticate("other-user", "DragonMaster!2026", store) is None

    result = await auth.authenticate("admin", "DragonMaster!2026", store)
    assert result is not None
    token, username, expires_at = result
    assert username == "admin"
    assert expires_at > auth.create_access_token("admin")[1] - timedelta(seconds=5)

    verified_user, _ = auth.verify_token(token)
    assert verified_user == "admin"


def test_verify_token_rejects_expired_and_tampered_tokens(tmp_path: Path) -> None:
    """Expired or tampered JWT tokens raise HTTP 401."""
    settings = _make_settings(tmp_path)
    auth = AdminAuthService(settings)

    expired_token = jwt.encode(
        {"sub": "admin", "role": "admin", "iat": 1000, "exp": 1001},
        settings.jwt_secret,
        algorithm="HS256",
    )
    with pytest.raises(HTTPException) as exc_info:
        auth.verify_token(expired_token)
    assert exc_info.value.status_code == 401

    bad_sig_token = jwt.encode(
        {"sub": "admin", "role": "admin", "iat": 1000, "exp": 9999999999},
        "wrong-secret-key-at-least-32-chars",
        algorithm="HS256",
    )
    with pytest.raises(HTTPException) as exc_info2:
        auth.verify_token(bad_sig_token)
    assert exc_info2.value.status_code == 401


def test_settings_normalizes_quoted_and_double_dollar_bcrypt_hash(tmp_path: Path) -> None:
    """Settings strips single/double quotes and unescapes Docker Compose $$ in ADMIN_PASSWORD_HASH."""
    raw_hash = "$2b$12$G3enCc93/Js3Ii3l43iLt.t.Yt.RdmFSDOxv3VQzR27shjENByu0e"
    quoted = _make_settings(tmp_path, password_hash=f"'{raw_hash}'")
    assert quoted.admin_password_hash == raw_hash

    escaped = _make_settings(
        tmp_path,
        password_hash="$$2b$$12$$G3enCc93/Js3Ii3l43iLt.t.Yt.RdmFSDOxv3VQzR27shjENByu0e",
    )
    assert escaped.admin_password_hash == raw_hash
    auth = AdminAuthService(escaped)
    assert auth.verify_password("admin", escaped.admin_password_hash) is True

