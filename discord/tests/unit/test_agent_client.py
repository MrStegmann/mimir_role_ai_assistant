"""Unit tests for Discord AgentClient (POST /agent/query, campaigns, notes, and typed errors)."""

from __future__ import annotations

import json

import httpx
import pytest

from dmai_discord.agent_client import (
    AgentClient,
    AgentConnectionError,
    AgentEmptyResponseError,
    AgentServiceError,
    AgentTimeoutError,
)


def test_agent_client_rejects_invalid_url() -> None:
    with pytest.raises(ValueError):
        AgentClient(base_url="")
    with pytest.raises(ValueError):
        AgentClient(base_url="ftp://localhost:8000")


@pytest.mark.asyncio
async def test_agent_client_query_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/agent/query"
        body = json.loads(request.content.decode("utf-8"))
        assert body["session_key"] == "discord:thread:123"
        assert body["user_id"] == "999"
        return httpx.Response(
            200,
            json={
                "session_key": "discord:thread:123",
                "response": "### Bola de Fuego\nRegla verificada.",
                "intent": "rules_query",
                "decision": "llm_generated",
                "sources": ["arcane_spells.csv :: Bola de Fuego"],
                "llm_invoked": False,
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AgentClient(base_url="http://api-agent:8000", http_client=http_client)
        res = await client.query(session_key="discord:thread:123", query="Bola de Fuego", user_id="999")
        assert "Bola de Fuego" in res.response


@pytest.mark.asyncio
async def test_agent_client_error_mapping() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as hc:
        client = AgentClient(base_url="http://api-agent:8000", http_client=hc)
        with pytest.raises(AgentTimeoutError):
            await client.query(session_key="discord:dm:1", query="hola")

    def conn_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(conn_handler)) as hc:
        client = AgentClient(base_url="http://api-agent:8000", http_client=hc)
        with pytest.raises(AgentConnectionError):
            await client.query(session_key="discord:dm:1", query="hola")

    def empty_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"session_key": "discord:dm:1", "response": "   "})

    async with httpx.AsyncClient(transport=httpx.MockTransport(empty_handler)) as hc:
        client = AgentClient(base_url="http://api-agent:8000", http_client=hc)
        with pytest.raises(AgentEmptyResponseError):
            await client.query(session_key="discord:dm:1", query="hola")

    def err_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "unavailable"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(err_handler)) as hc:
        client = AgentClient(base_url="http://api-agent:8000", http_client=hc)
        with pytest.raises(AgentServiceError):
            await client.query(session_key="discord:dm:1", query="hola")
