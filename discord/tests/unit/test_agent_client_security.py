"""Offline deterministic security tests for discord-bot AgentClient and logging sanitization."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from loguru import logger

from dmai_discord.agent_client import AgentClient, AgentQueryRequest
from dmai_discord.main import sanitizing_filter


@pytest.mark.asyncio
async def test_agent_client_sends_service_token_and_omits_none_user_id() -> None:
    captured_headers: list[dict[str, str]] = []
    captured_bodies: list[dict[str, Any]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_headers.append(dict(request.headers))
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "session_key": "discord:thread:1",
                "response": "Respuesta válida.",
            },
        )

    token = "t" * 40
    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as http_client:
        client = AgentClient(
            base_url="http://127.0.0.1:8000",
            service_token=token,
            http_client=http_client,
        )
        await client.query(session_key="discord:thread:1", query="hola", user_id=None)

    assert captured_headers[0].get("x-agent-service-token") == token
    assert "user_id" not in captured_bodies[0]

    req = AgentQueryRequest(session_key="discord:thread:1", query="hola", user_id="None")
    assert req.user_id is None
    assert "user_id" not in req.model_dump(exclude_none=True)


def test_discord_loguru_sanitizes_secrets_queries_and_pii() -> None:
    record: dict[str, Any] = {
        "message": "email user@example.com phone +34 600 111 222 mongo mongodb+srv://u:p@host/db",
        "extra": {
            "raw_query": "consulta secreta",
            "discord_token": "tok-super-secret",
            "safe_key": "ok",
        },
    }
    assert sanitizing_filter(record) is True
    assert "user@example.com" not in record["message"]
    assert "600 111 222" not in record["message"]
    assert "mongodb+srv://" not in record["message"]
    assert record["extra"]["raw_query"] == "[REDACTED]"
    assert record["extra"]["discord_token"] == "[REDACTED]"
    assert record["extra"]["safe_key"] == "ok"
