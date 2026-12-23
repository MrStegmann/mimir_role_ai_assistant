"""Unit tests for OllamaLLMClient (POST /api/chat payload, temperature, check_health, error handling)."""

from __future__ import annotations

import json
import httpx
import pytest

from dmai_agent.llm.ollama_client import (
    TRUNCATION_NOTICE,
    DeterministicLLMClient,
    OllamaConnectionError,
    OllamaLLMClient,
    OllamaResponseError,
    OllamaTimeoutError,
    OllamaTruncatedError,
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
async def test_ollama_client_temperature_override_forces_deterministic_sampling() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "Respuesta determinista."}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="llama3.1:8b",
            temperature=0.7,
            http_client=http_client,
        )
        await client.generate("SYS", "USER", temperature=0.0)

    body = captured["body"]
    assert isinstance(body, dict)
    assert body["options"] == {"temperature": 0.0}


class _TemperatureRecordingLLM:
    def __init__(self) -> None:
        self.temperatures: list[float | None] = []

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
    ) -> str:
        self.temperatures.append(temperature)
        return "ok"

    def close(self) -> None:
        return None


class _TwoArgLLM:
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        return "ok"

    def close(self) -> None:
        return None


@pytest.mark.asyncio
async def test_deterministic_adapter_forces_zero_for_temperature_aware_clients() -> None:
    base = _TemperatureRecordingLLM()
    wrapped = DeterministicLLMClient(base)

    assert await wrapped.generate("SYS", "USER") == "ok"
    assert base.temperatures == [0.0]


@pytest.mark.asyncio
async def test_deterministic_adapter_preserves_clients_without_override() -> None:
    wrapped = DeterministicLLMClient(_TwoArgLLM())

    assert await wrapped.generate("SYS", "USER") == "ok"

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


@pytest.mark.asyncio
async def test_ollama_client_sends_think_false_when_disabled() -> None:
    captured_bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "Respuesta directa sin thinking."}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="qwen3:8b",
            think=False,
            http_client=http_client,
        )
        await client.generate("SYS", "USER")
        await client.generate_with_tools(
            "SYS",
            "USER",
            tools=[{"type": "function", "function": {"name": "ping", "parameters": {"type": "object"}}}],
            tool_executor=lambda _n, _a: "ok",  # type: ignore[arg-type,return-value]
        )
        await client.generate("SYS", "USER", think=True)

    assert captured_bodies[0]["think"] is False
    assert captured_bodies[1]["think"] is False
    assert captured_bodies[2]["think"] is True


@pytest.mark.asyncio
async def test_ollama_client_supports_optional_options_and_validates_num_ctx() -> None:
    captured_bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "OK."}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="rol-qwen3:latest",
            temperature=0.2,
            http_client=http_client,
        )
        await client.generate(
            "SYS",
            "USER",
            temperature=0.0,
            think=False,
            options={"num_predict": 256, "repeat_penalty": 1.1, "top_k": 40, "top_p": 0.9, "num_ctx": 8192},
        )
        with pytest.raises(ValueError, match="8192"):
            await client.generate("SYS", "USER", options={"num_ctx": 16384})

    assert captured_bodies[0]["think"] is False
    assert captured_bodies[0]["options"] == {
        "temperature": 0.0,
        "num_predict": 256,
        "repeat_penalty": 1.1,
        "top_k": 40,
        "top_p": 0.9,
        "num_ctx": 8192,
    }


class _FullOptionsRecordingLLM:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        think: bool | None = None,
        options: dict[str, object] | None = None,
    ) -> str:
        self.calls.append({"temperature": temperature, "think": think, "options": options})
        return "ok"

    def close(self) -> None:
        return None


@pytest.mark.asyncio
async def test_deterministic_adapter_preserves_explicit_profile_parameters() -> None:
    base = _FullOptionsRecordingLLM()
    wrapped = DeterministicLLMClient(base)

    # Default call without temperature still forces 0.0
    await wrapped.generate("SYS", "USER")
    # Explicit profile call preserves temperature, think, and options
    await wrapped.generate(
        "SYS",
        "USER",
        temperature=0.25,
        think=False,
        options={"repeat_penalty": 1.1, "num_predict": 300},
    )

    assert base.calls[0] == {"temperature": 0.0, "think": None, "options": None}
    assert base.calls[1] == {
        "temperature": 0.25,
        "think": False,
        "options": {"repeat_penalty": 1.1, "num_predict": 300},
    }


@pytest.mark.asyncio
async def test_ollama_client_raises_truncated_error_for_structured_format_without_notice() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "qwen3.5:4b",
                "done_reason": "length",
                "message": {"role": "assistant", "content": '{"checks": [{"claim": "parcial"'},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaLLMClient(
            base_url="http://localhost:11434",
            model="qwen3.5:4b",
            http_client=http_client,
        )
        with pytest.raises(OllamaTruncatedError) as exc_info:
            await client.generate(
                "SYS",
                "USER",
                format={"type": "object", "properties": {"checks": {"type": "array"}}},
            )

    assert TRUNCATION_NOTICE.strip() not in str(exc_info.value)
    assert isinstance(exc_info.value, OllamaResponseError)


@pytest.mark.asyncio
async def test_ollama_client_logs_bounded_http_error_excerpt_and_options() -> None:
    from loguru import logger

    records: list[dict[str, object]] = []
    sink_id = logger.add(lambda msg: records.append(msg.record["extra"]), level="ERROR")
    long_error = "bad request detail " + ("x" * 600)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text=long_error)

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = OllamaLLMClient(
                base_url="http://localhost:11434",
                model="qwen3.5:4b",
                http_client=http_client,
            )
            with pytest.raises(OllamaResponseError):
                await client.generate(
                    "SYS",
                    "USER PROMPT",
                    options={"num_predict": 1536},
                )
    finally:
        logger.remove(sink_id)

    assert records
    extra = records[0]
    excerpt = str(extra.get("response_excerpt", ""))
    assert "bad request detail" in excerpt
    assert len(excerpt) <= 401
    assert extra.get("prompt_chars") == len("SYS") + len("USER PROMPT")
    assert extra.get("options") == {"temperature": 0.0, "num_predict": 1536}
