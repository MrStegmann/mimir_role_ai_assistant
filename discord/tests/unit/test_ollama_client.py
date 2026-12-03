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


async def test_fetch_guarded_context_logs_errors_on_timeout_connection_and_http_failure() -> None:
    """fetch_guarded_context logs structured errors on timeout, connection error, HTTP 500, and invalid JSON."""
    client = OllamaClient(
        base_url="http://ollama.test:11434",
        model="test-ollama-model",
    )

    scenarios = [
        (
            "timeout",
            lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("RAG timeout", request=req)),
            OllamaTimeoutError,
            "Timeout",
        ),
        (
            "connection",
            lambda req: (_ for _ in ()).throw(httpx.ConnectError("Connection refused", request=req)),
            OllamaConnectionError,
            "Error de conexión",
        ),
        (
            "http_500",
            lambda req: httpx.Response(500, text="Internal Server Error"),
            OllamaServiceError,
            "Error HTTP 500",
        ),
        (
            "invalid_json",
            lambda req: httpx.Response(200, content=b"not-json"),
            OllamaServiceError,
            "Respuesta inválida",
        ),
    ]

    for label, handler, expected_exc, expected_log_fragment in scenarios:
        log_records: list[str] = []
        sink_id = logger.add(lambda msg: log_records.append(str(msg)), level="WARNING")
        try:
            transport = httpx.MockTransport(handler)
            async with httpx.AsyncClient(transport=transport) as http_client:
                with pytest.raises(expected_exc):
                    await client.fetch_guarded_context(
                        context_api_url="http://api-agent.test:8000",
                        session_key=f"discord:dm:{label}",
                        query="¿Cómo funciona la magia?",
                        http_client=http_client,
                    )
        finally:
            logger.remove(sink_id)

        assert any(
            expected_log_fragment in entry and f"discord:dm:{label}" in entry
            for entry in log_records
        ), f"Expected '{expected_log_fragment}' in logs for scenario {label}: {log_records}"

    await client.aclose()


def test_configure_logging_routes_discord_stdlib_records_to_loguru() -> None:
    """configure_logging bridges stdlib discord loggers to loguru and sanitizes startup URLs."""
    import logging

    from dmai_discord.main import _sanitize_url_for_log, configure_logging

    configure_logging()
    log_records: list[str] = []
    sink_id = logger.add(lambda msg: log_records.append(str(msg)), level="INFO")
    try:
        logging.getLogger("discord.client").error("Simulated gateway error")
        logging.getLogger("discord").warning("Simulated discord warning")
    finally:
        logger.remove(sink_id)

    combined = "\n".join(log_records)
    assert "Simulated gateway error" in combined
    assert "Simulated discord warning" in combined
    assert _sanitize_url_for_log("http://user:secret@localhost:8000/path") == "http://localhost:8000"


async def test_fetch_guarded_context_forwards_timeout_and_recent_history_in_default_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default (non-injected) httpx.AsyncClient path uses timeout_seconds and sends recent_history in JSON payload."""
    import json

    captured: dict[str, object] = {}

    class _CapturingAsyncClient:
        def __init__(self, *, timeout: httpx.Timeout, **kwargs: object) -> None:
            captured["timeout"] = timeout

        async def __aenter__(self) -> "_CapturingAsyncClient":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, *, json: dict[str, object]) -> httpx.Response:
            captured["url"] = url
            captured["json"] = json
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "session_key": "discord:dm:123",
                    "intent": "rules_query",
                    "decision": "ready_for_ollama",
                    "allow_llm": True,
                    "system_prompt": "SYS",
                    "user_prompt": "USR",
                    "sources": ["manual.md :: Reglas"],
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", _CapturingAsyncClient)

    client = OllamaClient(
        base_url="http://ollama.test:11434",
        model="test-ollama-model",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200))),
    )
    history = [
        OllamaChatMessage(role="user", content="¿Qué es el Karma?"),
        OllamaChatMessage(
            role="assistant",
            content="El Karma mide el equilibrio.\n\nFuentes del manual:\n- karma.md",
        ),
    ]
    result = await client.fetch_guarded_context(
        context_api_url="http://api-agent.test:8000",
        session_key="discord:dm:123",
        query="¿Y cómo sube?",
        recent_history=history,
        timeout_seconds=45.0,
    )

    assert result.allow_llm is True
    assert captured["url"] == "http://api-agent.test:8000/agent/context"
    assert isinstance(captured["timeout"], httpx.Timeout)
    assert captured["timeout"].read == 45.0
    sent_payload = captured["json"]
    assert isinstance(sent_payload, dict)
    assert sent_payload["session_key"] == "discord:dm:123"
    assert sent_payload["query"] == "¿Y cómo sube?"
    assert sent_payload["recent_history"] == [
        {"role": "user", "content": "¿Qué es el Karma?"},
        {"role": "assistant", "content": "El Karma mide el equilibrio."},
    ]
    await client.aclose()
    assert _sanitize_url_for_log(None) == "disabled"
