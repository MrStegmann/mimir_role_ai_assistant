"""Unit tests for AgentClient with httpx.MockTransport covering 200 OK, Timeout, 429, 5xx, and RequestError (User Story 3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
from loguru import logger
import pytest

from dmai_discord.agent_client import (
    AgentClient,
    AgentRateLimitError,
    AgentServiceError,
    AgentTimeoutError,
)
from dmai_discord.config import DiscordBotSettings


async def test_agent_client_200_ok_and_query_truncation() -> None:
    """AgentClient sends POST /agent/query, parses 200 OK response, and guards >4000 char queries."""
    captured_requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/agent/query"
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append(body)
        return httpx.Response(
            200,
            json={
                "session_key": body["session_key"],
                "response": "Respuesta oficial del manual.",
                "intent": "rules_query",
                "decision": "rag_generate",
                "sources": ["manual.md#combate"],
                "max_score": 0.91,
                "llm_invoked": True,
                "persistence_available": True,
                "character_sheet": None,
                "next_suggested_step": None,
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://api-agent:8000", transport=transport) as http_client:
        client = AgentClient(base_url="http://api-agent:8000", http_client=http_client)
        long_query = "A" * 4500
        res = await client.query("discord:thread:12345", long_query)

    assert res.session_key == "discord:thread:12345"
    assert res.response == "Respuesta oficial del manual."
    assert len(str(captured_requests[0]["query"])) == 4000


async def test_agent_client_maps_timeout_exception() -> None:
    """TimeoutException is mapped to AgentTimeoutError with a friendly Spanish message and logs base_url."""
    log_records: list[str] = []
    sink_id = logger.add(lambda msg: log_records.append(str(msg)), level="WARNING")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Inference timed out", request=request)

    try:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://api-agent:8000", transport=transport
        ) as http_client:
            client = AgentClient(base_url="http://api-agent:8000", http_client=http_client)
            with pytest.raises(AgentTimeoutError) as exc_info:
                await client.query("discord:dm:999", "¿Cómo funciona la iniciativa?")
    finally:
        logger.remove(sink_id)

    assert "tiempo máximo de espera" in exc_info.value.user_message
    assert exc_info.value.reason == "timeout"
    assert any("http://api-agent:8000" in entry and "discord:dm:999" in entry for entry in log_records)


async def test_agent_client_maps_429_rate_limit() -> None:
    """HTTP 429 is mapped to AgentRateLimitError."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"detail": "Rate limit exceeded"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://api-agent:8000", transport=transport) as http_client:
        client = AgentClient(base_url="http://api-agent:8000", http_client=http_client)
        with pytest.raises(AgentRateLimitError) as exc_info:
            await client.query("discord:thread:12345", "¿Qué razas existen?")

    assert exc_info.value.status_code == 429
    assert "demasiadas consultas" in exc_info.value.user_message


@pytest.mark.parametrize("status_code", [400, 422, 500, 503])
async def test_agent_client_maps_4xx_and_5xx_errors(status_code: int) -> None:
    """HTTP 4xx and 5xx responses are mapped to AgentServiceError."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json={"detail": "Backend error"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://api-agent:8000", transport=transport) as http_client:
        client = AgentClient(base_url="http://api-agent:8000", http_client=http_client)
        with pytest.raises(AgentServiceError) as exc_info:
            await client.query("discord:thread:12345", "Consulta de prueba")

    assert exc_info.value.status_code == status_code
    assert "no está disponible temporalmente" in exc_info.value.user_message


async def test_agent_client_maps_network_request_error() -> None:
    """Network connection errors (ConnectError) are mapped to AgentServiceError and log base_url."""
    log_records: list[str] = []
    sink_id = logger.add(lambda msg: log_records.append(str(msg)), level="ERROR")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    try:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://localhost:8000", transport=transport
        ) as http_client:
            client = AgentClient(base_url="http://localhost:8000", http_client=http_client)
            with pytest.raises(AgentServiceError) as exc_info:
                await client.query("discord:dm:777", "Hola")
    finally:
        logger.remove(sink_id)

    assert exc_info.value.reason == "network_error"
    assert "no está disponible temporalmente" in exc_info.value.user_message
    assert any("http://localhost:8000" in entry and "discord:dm:777" in entry for entry in log_records)


def test_docker_compose_isolates_discord_bot_agent_api_url(
    test_env_vars: dict[str, Any],
) -> None:
    """docker-compose.yml routes discord-bot to http://api-agent:8000 via DOCKER_AGENT_API_URL while DiscordBotSettings defaults to http://localhost:8000 for local runs."""
    repo_root = Path(__file__).resolve().parents[3]
    compose_text = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")

    assert "AGENT_API_URL=${DOCKER_AGENT_API_URL:-http://api-agent:8000}" in compose_text
    assert "AGENT_API_URL=${AGENT_API_URL:-http://api-agent:8000}" not in compose_text

    env_without_url = {k: v for k, v in test_env_vars.items() if k != "AGENT_API_URL"}
    settings = DiscordBotSettings(_env_file=None, **env_without_url)
    assert settings.agent_api_url == "http://localhost:8000"


def test_env_example_client_timeout_exceeds_agent_generation_budget() -> None:
    """agent-query-timeout-cpu: bot HTTP timeout must exceed the agent's generation budget."""
    env_path = Path(__file__).resolve().parents[3] / ".env.example"
    values = dict(
        line.split("=", 1)
        for line in env_path.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    )
    assert float(values["AGENT_API_TIMEOUT_SECONDS"]) > float(values["LLM_GENERATION_TIMEOUT_SECONDS"])
