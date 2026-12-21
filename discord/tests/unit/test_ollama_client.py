"""Unit tests for OllamaClient with httpx.MockTransport covering 200 OK, payload order, truncation, and typed error mapping (T036)."""

from __future__ import annotations

import json

import httpx
from loguru import logger
import pytest

from dmai_discord.ollama_client import (
    DEFAULT_SYSTEM_PROMPT,
    OllamaChatMessage,
    OllamaClient,
    OllamaConnectionError,
    OllamaEmptyResponseError,
    OllamaModelNotFoundError,
    OllamaRateLimitError,
    OllamaServiceError,
    OllamaTimeoutError,
)


def test_ollama_client_constructor_validates_required_arguments() -> None:
    """OllamaClient rejects empty/invalid base_url, empty model, non-positive timeout, and empty system_prompt."""
    with pytest.raises(ValueError):
        OllamaClient(base_url="", model="test-model")
    with pytest.raises(ValueError):
        OllamaClient(base_url="not-a-url", model="test-model")
    with pytest.raises(ValueError):
        OllamaClient(base_url="http://ollama.test:11434", model="   ")
    with pytest.raises(ValueError):
        OllamaClient(base_url="http://ollama.test:11434", model="test-model", timeout_seconds=0)
    with pytest.raises(ValueError):
        OllamaClient(base_url="http://ollama.test:11434", model="test-model", system_prompt="  ")


async def test_ollama_client_200_ok_ordering_telemetry_ignored_and_truncation() -> None:
    """OllamaClient posts to /api/chat with stream=False, [system, *history, user] ordering, ignores telemetry, and truncates >4000 chars."""
    captured_requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/chat"
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append(body)
        return httpx.Response(
            200,
            json={
                "model": body["model"],
                "created_at": "2026-12-02T12:00:00Z",
                "message": {
                    "role": "assistant",
                    "content": "Para un elfo explorador destacan agilidad y percepción.",
                },
                "done": True,
                "done_reason": "stop",
                "total_duration": 123456789,
                "load_duration": 1000000,
                "prompt_eval_count": 42,
                "eval_count": 24,
            },
        )

    history = [
        OllamaChatMessage(role="user", content="Quiero crear un elfo explorador."),
        OllamaChatMessage(role="assistant", content="¡Genial! Empecemos por los atributos."),
    ]
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://ollama.test:11434", transport=transport) as http_client:
        client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="test-ollama-model",
            http_client=http_client,
        )
        long_prompt = "Z" * 4500
        response = await client.chat(
            session_key="discord:thread:12345",
            user_message=long_prompt,
            history=history,
        )

    assert response.model == "test-ollama-model"
    assert response.done is True
    assert response.message.content == "Para un elfo explorador destacan agilidad y percepción."

    payload = captured_requests[0]
    assert payload["model"] == "test-ollama-model"
    assert payload["stream"] is False
    messages = payload["messages"]
    assert isinstance(messages, list)
    assert len(messages) == 4
    assert messages[0] == {"role": "system", "content": DEFAULT_SYSTEM_PROMPT}
    assert messages[1] == {"role": "user", "content": "Quiero crear un elfo explorador."}
    assert messages[2] == {"role": "assistant", "content": "¡Genial! Empecemos por los atributos."}
    assert messages[3]["role"] == "user"
    assert len(messages[3]["content"]) == 4000


async def test_ollama_client_maps_timeout_exception() -> None:
    """TimeoutException maps to OllamaTimeoutError without exposing internal URLs to Discord."""
    log_records: list[str] = []
    sink_id = logger.add(lambda msg: log_records.append(str(msg)), level="WARNING")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Ollama read timeout", request=request)

    try:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://ollama.test:11434", transport=transport
        ) as http_client:
            client = OllamaClient(
                base_url="http://ollama.test:11434",
                model="test-ollama-model",
                timeout_seconds=15.0,
                http_client=http_client,
            )
            with pytest.raises(OllamaTimeoutError) as exc_info:
                await client.chat(session_key="discord:dm:999", user_message="¿Cómo funciona la iniciativa?")
    finally:
        logger.remove(sink_id)

    assert exc_info.value.reason == "timeout"
    assert "tiempo máximo de espera" in exc_info.value.user_message
    assert "11434" not in exc_info.value.user_message
    assert "ollama.test" not in exc_info.value.user_message
    assert any("discord:dm:999" in entry and "test-ollama-model" in entry for entry in log_records)


async def test_ollama_client_maps_404_model_not_found() -> None:
    """HTTP 404 maps to OllamaModelNotFoundError and logs the missing model name."""
    log_records: list[str] = []
    sink_id = logger.add(lambda msg: log_records.append(str(msg)), level="ERROR")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model 'missing-model' not found"})

    try:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://ollama.test:11434", transport=transport
        ) as http_client:
            client = OllamaClient(
                base_url="http://ollama.test:11434",
                model="missing-model",
                http_client=http_client,
            )
            with pytest.raises(OllamaModelNotFoundError) as exc_info:
                await client.chat(session_key="discord:thread:55", user_message="Hola")
    finally:
        logger.remove(sink_id)

    assert exc_info.value.status_code == 404
    assert exc_info.value.reason == "model_not_found"
    assert "modelo configurado" in exc_info.value.user_message
    assert "ollama.test" not in exc_info.value.user_message
    assert any("missing-model" in entry for entry in log_records)


async def test_ollama_client_maps_429_rate_limit() -> None:
    """HTTP 429 maps to OllamaRateLimitError."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "Too many requests"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://ollama.test:11434", transport=transport) as http_client:
        client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="test-ollama-model",
            http_client=http_client,
        )
        with pytest.raises(OllamaRateLimitError) as exc_info:
            await client.chat(session_key="discord:thread:12345", user_message="¿Qué razas existen?")

    assert exc_info.value.status_code == 429
    assert exc_info.value.reason == "rate_limit"
    assert "demasiadas consultas" in exc_info.value.user_message


@pytest.mark.parametrize("status_code", [400, 422, 500, 503])
async def test_ollama_client_maps_other_4xx_and_5xx_errors(status_code: int) -> None:
    """Other HTTP 4xx/5xx responses map to OllamaServiceError."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json={"error": "Internal Ollama failure"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://ollama.test:11434", transport=transport) as http_client:
        client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="test-ollama-model",
            http_client=http_client,
        )
        with pytest.raises(OllamaServiceError) as exc_info:
            await client.chat(session_key="discord:thread:12345", user_message="Consulta de prueba")

    assert exc_info.value.status_code == status_code
    assert exc_info.value.reason == f"http_{status_code}"
    assert "ollama.test" not in exc_info.value.user_message


async def test_ollama_client_maps_network_request_error() -> None:
    """ConnectError / RequestError maps to OllamaConnectionError without exposing URLs."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://ollama.test:11434", transport=transport) as http_client:
        client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="test-ollama-model",
            http_client=http_client,
        )
        with pytest.raises(OllamaConnectionError) as exc_info:
            await client.chat(session_key="discord:dm:777", user_message="Hola")

    assert exc_info.value.reason == "connection_error"
    assert "no está disponible temporalmente" in exc_info.value.user_message
    assert "11434" not in exc_info.value.user_message
    assert "ollama.test" not in exc_info.value.user_message


@pytest.mark.parametrize(
    "response_body",
    [
        b"not-valid-json",
        b'{"unexpected": "schema"}',
    ],
)
async def test_ollama_client_maps_invalid_json_or_schema_to_service_error(
    response_body: bytes,
) -> None:
    """Malformed JSON or missing message object maps to OllamaServiceError(reason='invalid_response')."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=response_body, headers={"content-type": "application/json"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://ollama.test:11434", transport=transport) as http_client:
        client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="test-ollama-model",
            http_client=http_client,
        )
        with pytest.raises(OllamaServiceError) as exc_info:
            await client.chat(session_key="discord:dm:777", user_message="Hola")

    assert exc_info.value.reason == "invalid_response"


@pytest.mark.parametrize("empty_content", ["", "   ", "\n\t  "])
async def test_ollama_client_maps_empty_content_to_empty_response_error(
    empty_content: str,
) -> None:
    """Empty or whitespace-only assistant content raises OllamaEmptyResponseError."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "test-ollama-model",
                "message": {"role": "assistant", "content": empty_content},
                "done": True,
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://ollama.test:11434", transport=transport) as http_client:
        client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="test-ollama-model",
            http_client=http_client,
        )
        with pytest.raises(OllamaEmptyResponseError) as exc_info:
            await client.chat(session_key="discord:dm:777", user_message="Hola")

    assert exc_info.value.reason == "empty_response"
    assert "respuesta vacía" in exc_info.value.user_message


async def test_ollama_client_detects_done_reason_length_truncation() -> None:
    """When Ollama stops with done_reason='length', trailing dangling bullets are cleaned and a notice is appended."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "test-ollama-model",
                "message": {"role": "assistant", "content": "Explicación parcial del conjuro.\n- "},
                "done": True,
                "done_reason": "length",
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://ollama.test:11434", transport=transport) as http_client:
        client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="test-ollama-model",
            http_client=http_client,
        )
        response = await client.chat(session_key="discord:dm:777", user_message="¿Cómo funciona Bola de fuego?")

    assert response.done_reason == "length"
    assert "Explicación parcial del conjuro." in response.message.content
    assert "límite de longitud" in response.message.content


async def test_ollama_client_sends_think_flag_when_configured() -> None:
    """OllamaClient omits 'think' when None and sends 'think': false/true when configured or overridden."""
    captured_requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "model": "qwen3:8b",
                "message": {"role": "assistant", "content": "Respuesta rápida."},
                "done": True,
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://ollama.test:11434", transport=transport) as http_client:
        default_client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="qwen3:8b",
            http_client=http_client,
        )
        await default_client.chat(session_key="discord:dm:1", user_message="Hola")

        no_think_client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="qwen3:8b",
            think=False,
            http_client=http_client,
        )
        await no_think_client.chat(session_key="discord:dm:1", user_message="Hola")
        await no_think_client.chat(session_key="discord:dm:1", user_message="Hola", think=True)

    assert "think" not in captured_requests[0]
    assert captured_requests[1]["think"] is False
    assert captured_requests[2]["think"] is True


async def test_fetch_guarded_context_sends_full_payload_and_respects_timeout_default_branch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default http_client=None branch sends recent_history (without manual footer) and honors timeout_seconds."""
    captured: list[tuple[str, dict[str, object], float | None]] = []
    created_timeouts: list[float | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/agent/context"
        body = json.loads(request.content.decode("utf-8"))
        captured.append((str(request.url), body, created_timeouts[-1]))
        return httpx.Response(
            200,
            json={
                "session_key": body["session_key"],
                "intent": "rules_qa",
                "decision": "grounded_rag",
                "allow_llm": True,
                "system_prompt": "sys",
                "user_prompt": "usr",
            },
        )

    real_async_client = httpx.AsyncClient

    def fake_async_client(*args: object, **kwargs: object) -> httpx.AsyncClient:
        timeout = kwargs.get("timeout")
        if isinstance(timeout, httpx.Timeout):
            created_timeouts.append(timeout.read)
        else:
            created_timeouts.append(None)
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_async_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "AsyncClient", fake_async_client)

    client = OllamaClient(
        base_url="http://ollama.test:11434",
        model="test-ollama-model",
        http_client=real_async_client(
            base_url="http://ollama.test:11434",
            transport=httpx.MockTransport(handler),
        ),
    )
    try:
        history = [
            OllamaChatMessage(role="user", content="¿Qué hace Bola de fuego?"),
            OllamaChatMessage(
                role="assistant",
                content="Inflige daño de fuego.\n\nFuentes del manual: PHB p. 241",
            ),
        ]
        result = await client.fetch_guarded_context(
            context_api_url="http://rag.test:8000",
            session_key="discord:dm:236979373134184449",
            query="¿Y su alcance?",
            recent_history=history,
            timeout_seconds=45.0,
        )
    finally:
        await client.aclose()

    assert result.session_key == "discord:dm:236979373134184449"
    assert len(captured) == 1
    _, body, read_timeout = captured[0]
    assert read_timeout == 45.0
    assert body == {
        "session_key": "discord:dm:236979373134184449",
        "query": "¿Y su alcance?",
        "recent_history": [
            {"role": "user", "content": "¿Qué hace Bola de fuego?"},
            {"role": "assistant", "content": "Inflige daño de fuego."},
        ],
    }


async def test_fetch_guarded_context_sends_full_payload_with_injected_client() -> None:
    """Injected http_client branch sends complete payload including recent_history."""
    captured_bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/agent/context"
        body = json.loads(request.content.decode("utf-8"))
        captured_bodies.append(body)
        return httpx.Response(
            200,
            json={
                "session_key": body["session_key"],
                "intent": "rules_qa",
                "decision": "grounded_rag",
                "allow_llm": True,
                "system_prompt": "sys",
                "user_prompt": "usr",
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="http://rag.test:8000", transport=transport) as injected:
        client = OllamaClient(
            base_url="http://ollama.test:11434",
            model="test-ollama-model",
            http_client=injected,
        )
        await client.fetch_guarded_context(
            context_api_url="http://rag.test:8000",
            session_key="discord:dm:1",
            query="¿Qué rango tiene?",
            recent_history=[
                OllamaChatMessage(role="user", content="Háblame de Misil mágico."),
            ],
            http_client=injected,
        )

    assert captured_bodies == [
        {
            "session_key": "discord:dm:1",
            "query": "¿Qué rango tiene?",
            "recent_history": [
                {"role": "user", "content": "Háblame de Misil mágico."},
            ],
        }
    ]
