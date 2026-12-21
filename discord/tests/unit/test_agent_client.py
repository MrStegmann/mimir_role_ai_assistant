"""Unit tests for Discord AgentClient (POST /agent/query, campaigns, notes, and typed errors)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from loguru import logger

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


@pytest.mark.asyncio
async def test_agent_client_connection_error_logs_sanitized_endpoint() -> None:
    captured: list[str] = []
    sink_id = logger.add(lambda message: captured.append(str(message)), level="WARNING")
    try:
        def conn_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused", request=request)

        async with httpx.AsyncClient(transport=httpx.MockTransport(conn_handler)) as hc:
            client = AgentClient(
                base_url="http://user:secret@api-agent:8000",
                service_token="super-secret-token-value",
                http_client=hc,
            )
            with pytest.raises(AgentConnectionError) as exc_info:
                await client.query(session_key="discord:dm:1", query="consulta privada")
    finally:
        logger.remove(sink_id)

    err_text = str(exc_info.value)
    assert "ConnectError" in err_text
    assert "http://api-agent:8000/agent/query" in err_text
    assert "secret" not in err_text
    assert "super-secret-token-value" not in err_text
    assert "consulta privada" not in err_text

    log_output = "\n".join(captured)
    assert "http://api-agent:8000/agent/query" in log_output
    assert "ConnectError" in log_output
    assert "connection refused" in log_output
    assert "secret" not in log_output
    assert "super-secret-token-value" not in log_output
    assert "consulta privada" not in log_output


def test_docker_compose_decouples_discord_bot_agent_api_url() -> None:
    compose_path = Path(__file__).resolve().parents[3] / "docker-compose.yml"
    compose_text = compose_path.read_text(encoding="utf-8")
    assert "AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}" in compose_text
    assert "AGENT_API_URL=${AGENT_API_URL:-http://api-agent:8000}" not in compose_text
