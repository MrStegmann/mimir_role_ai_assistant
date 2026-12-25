"""Unit tests for AgentClient.report_error() non-blocking telemetry reporting."""

from __future__ import annotations

import json
import httpx
import pytest

from dmai_discord.agent_client import AgentClient


@pytest.mark.asyncio
async def test_report_error_sends_closed_catalog_origin_and_service_token():
    captured: dict[str, object] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            202,
            json={"accepted": True, "record_type": "error", "origin": "error_discord_bot"},
        )

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AgentClient(
            base_url="http://agent.local:8000",
            service_token="discord-test-service-token",
            http_client=http_client,
        )
        ok = await client.report_error(
            message="Timeout conectando con api-agent",
            detail="ReadTimeout",
            session_key="discord:dm:999",
            user_id="999",
            error_code="timeout",
        )

    assert ok is True
    assert captured["url"] == "http://agent.local:8000/telemetry/events"
    headers = captured["headers"]
    assert isinstance(headers, dict)
    assert headers.get("x-agent-service-token") == "discord-test-service-token"
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["origin"] == "error_discord_bot"
    assert body["source"] == "discord"
    assert body["error_code"] == "timeout"


@pytest.mark.asyncio
async def test_report_error_swallows_network_and_timeout_failures():
    def _failing_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("network down")

    transport = httpx.MockTransport(_failing_handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AgentClient(
            base_url="http://agent.local:8000",
            service_token="token",
            http_client=http_client,
        )
        ok = await client.report_error(message="Fallo de prueba")

    assert ok is False
