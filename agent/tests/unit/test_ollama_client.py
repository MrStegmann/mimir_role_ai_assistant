"""Unit tests for OllamaLLMClient (POST /api/chat payload, temperature, check_health, error handling)."""

from __future__ import annotations

import json
import httpx
import pytest

from dmai_agent.llm.ollama_client import (
    OllamaConnectionError,
    OllamaLLMClient,
    OllamaResponseError,
    OllamaTimeoutError,
)


@pytest.mark.asyncio
async def test_ollama_client_sends_expected_chat_payload_and_returns_content() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["method"] = request.method
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"model": "llama3.1:8b", "message": {"role": "assistant", "content": "  Respuesta grounded.  "}},
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434/",
            model="llama3.1:8b",
            timeout_seconds=30.0,
            temperature=0.05,
            http_client=http_client,
        )
        output = await client.generate(system_prompt="SYS", user_prompt="USER")

    assert output == "Respuesta grounded."
    assert captured["method"] == "POST"
    assert captured["url"] == "http://localhost:11434/api/chat"
    assert captured["body"] == {
        "model": "llama3.1:8b",
        "messages": [
            {"role": "system", "content": "SYS"},
            {"role": "user", "content": "USER"},
        ],
        "stream": False,
        "options": {"temperature": 0.05},
    }
    assert client.model_id == "llama3.1:8b"
    assert client.quantization_active == "ollama"


@pytest.mark.asyncio
async def test_ollama_client_check_health_true_and_false() -> None:
    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://localhost:11434/api/tags"
        return httpx.Response(200, json={"models": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="llama3.1:8b",
            http_client=http_client,
        )
        assert await client.check_health(timeout_seconds=1.0) is True

    def err_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    async with httpx.AsyncClient(transport=httpx.MockTransport(err_handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="llama3.1:8b",
            http_client=http_client,
        )
        assert await client.check_health(timeout_seconds=1.0) is False


@pytest.mark.asyncio
async def test_ollama_client_maps_timeout_connection_and_http_errors() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="llama3.1:8b",
            http_client=http_client,
        )
        with pytest.raises(OllamaTimeoutError):
            await client.generate("SYS", "USER")

    def conn_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    async with httpx.AsyncClient(transport=httpx.MockTransport(conn_handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="llama3.1:8b",
            http_client=http_client,
        )
        with pytest.raises(OllamaConnectionError):
            await client.generate("SYS", "USER")

    def empty_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "   "}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(empty_handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="llama3.1:8b",
            http_client=http_client,
        )
        with pytest.raises(OllamaResponseError):
            await client.generate("SYS", "USER")


@pytest.mark.asyncio
async def test_ollama_client_detects_done_reason_length_truncation() -> None:
    def truncated_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": "Regla parcial de combate.\n- "},
                "done": True,
                "done_reason": "length",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(truncated_handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="llama3.1:8b",
            http_client=http_client,
        )
        result = await client.generate("SYS", "USER")
        assert "Regla parcial de combate." in result
        assert "límite de longitud" in result
        assert not result.startswith("- ")
