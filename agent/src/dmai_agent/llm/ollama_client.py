"""Async HTTP client for local Ollama inference via POST /api/chat."""

from __future__ import annotations

import inspect
import json
import re
from typing import Any, Awaitable, Callable, Protocol, runtime_checkable
from urllib.parse import urlparse

import httpx
from loguru import logger

TRUNCATION_NOTICE = (
    "\n\n*(Nota: la respuesta alcanzó el límite de longitud del modelo y podría estar incompleta.)*"
)
_DANGLING_TAIL_RE = re.compile(r"\n+(?:[-*•]\s*|#{1,6}\s*|\*\*[^*\n]+:\*\*\s*)$")


def _clean_truncated_response(text: str) -> str:
    """Remove dangling empty list items or headings left by a length-truncated generation."""
    cleaned = text.strip()
    cleaned = _DANGLING_TAIL_RE.sub("", cleaned).rstrip()
    return f"{cleaned}{TRUNCATION_NOTICE}"


@runtime_checkable
class LLMClient(Protocol):
    """Protocol for async LLM inference consumed by AgentWorkflow."""

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Generate a response from system and user prompts."""
        ...

    def close(self) -> None:
        """Release underlying client resources."""
        ...


class OllamaClientError(RuntimeError):
    """Base error for local Ollama client failures."""


class OllamaTimeoutError(OllamaClientError):
    """Raised when Ollama exceeds the configured HTTP timeout."""


class OllamaConnectionError(OllamaClientError):
    """Raised when Ollama is unreachable or returns a transport error."""


class OllamaResponseError(OllamaClientError):
    """Raised when Ollama returns an unexpected HTTP status or malformed payload."""


class OllamaLLMClient:
    """Async Ollama /api/chat client implementing LLMClient without hardcoded URL/model defaults."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float = 120.0,
        temperature: float = 0.0,
        think: bool | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        cleaned_url = base_url.strip() if isinstance(base_url, str) else ""
        parsed = urlparse(cleaned_url)
        if not cleaned_url or parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                "OLLAMA_BASE_URL debe ser una URL válida con esquema http:// o https://."
            )

        cleaned_model = model.strip() if isinstance(model, str) else ""
        if not cleaned_model:
            raise ValueError("OLLAMA_MODEL es obligatorio y no puede estar vacío.")

        if timeout_seconds <= 0:
            raise ValueError("OLLAMA_TIMEOUT_SECONDS debe ser mayor que 0.")
        if not (0.0 <= temperature <= 1.0):
            raise ValueError("OLLAMA_TEMPERATURE debe estar entre 0.0 y 1.0.")
        if think is not None and not isinstance(think, bool):
            raise ValueError("OLLAMA_THINK debe ser un booleano (true/false) o None.")

        self.base_url = cleaned_url.rstrip("/")
        self.model = cleaned_model
        self.timeout_seconds = float(timeout_seconds)
        self.temperature = float(temperature)
        self.think = think
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(self.timeout_seconds),
        )
        self._closed = False

    @property
    def is_loaded(self) -> bool:
        return not self._closed

    @property
    def model_id(self) -> str:
        return self.model

    @property
    def quantization_active(self) -> str:
        return "ollama"

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        think: bool | None = None,
    ) -> str:
        """Send system and user prompts to Ollama POST /api/chat with stream=False.

        ``temperature`` allows deterministic callers (e.g. the rules_rag subgraph)
        to override the instance-wide sampling temperature without mutating the
        shared client. ``None`` keeps the configured value.
        """
        if self._closed:
            raise RuntimeError("OllamaLLMClient ya fue cerrado.")

        resolved_temperature = self.temperature if temperature is None else float(temperature)
        if not (0.0 <= resolved_temperature <= 1.0):
            raise ValueError("La temperatura de generación debe estar entre 0.0 y 1.0.")
        resolved_think = self.think if think is None else think
        if resolved_think is not None and not isinstance(resolved_think, bool):
            raise ValueError("think debe ser un booleano (true/false) o None.")

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {
                "temperature": resolved_temperature,
            },
        }
        if resolved_think is not None:
            payload["think"] = resolved_think

        try:
            response = await self._client.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.warning(
                "Timeout al consultar Ollama /api/chat",
                model=self.model,
                timeout_seconds=self.timeout_seconds,
            )
            raise OllamaTimeoutError(
                f"Ollama superó el timeout configurado de {self.timeout_seconds:.1f}s."
            ) from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code if exc.response is not None else "unknown"
            logger.error(
                "Error HTTP desde Ollama /api/chat",
                status_code=status_code,
                model=self.model,
            )
            raise OllamaResponseError(
                f"Ollama devolvió un estado HTTP inesperado ({status_code})."
            ) from exc
        except httpx.RequestError as exc:
            logger.error(
                "Error de conexión con Ollama /api/chat",
                model=self.model,
                error=str(exc),
            )
            raise OllamaConnectionError(
                "No se pudo conectar con la instancia local de Ollama."
            ) from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise OllamaResponseError("Respuesta JSON inválida desde Ollama.") from exc

        message = data.get("message") if isinstance(data, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise OllamaResponseError(
                "Ollama devolvió una respuesta vacía o sin campo message.content."
            )

        cleaned_content = content.strip()
        done_reason = data.get("done_reason") if isinstance(data, dict) else None
        if done_reason == "length":
            logger.warning(
                "Respuesta de Ollama truncada por límite de longitud (done_reason='length')",
                model=self.model,
                response_chars=len(cleaned_content),
            )
            return _clean_truncated_response(cleaned_content)

        return cleaned_content

    @property
    def supports_tools(self) -> bool:
        return True

    async def generate_with_tools(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        tools: list[dict[str, Any]],
        tool_executor: Callable[[str, dict[str, Any]], Awaitable[str]],
        max_tool_rounds: int = 3,
        temperature: float | None = None,
        think: bool | None = None,
        should_stop: Callable[[], bool] | None = None,
    ) -> str:
        """Send prompts + OpenAI/Ollama tool definitions to POST /api/chat and execute tool calls."""
        if self._closed:
            raise RuntimeError("OllamaLLMClient ya fue cerrado.")

        resolved_temperature = self.temperature if temperature is None else float(temperature)
        if not (0.0 <= resolved_temperature <= 1.0):
            raise ValueError("La temperatura de generación debe estar entre 0.0 y 1.0.")
        resolved_think = self.think if think is None else think
        if resolved_think is not None and not isinstance(resolved_think, bool):
            raise ValueError("think debe ser un booleano (true/false) o None.")

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        rounds = max(1, min(int(max_tool_rounds), 6))

        for _ in range(rounds + 1):
            payload: dict[str, Any] = {
                "model": self.model,
                "messages": messages,
                "tools": tools,
                "stream": False,
                "options": {
                    "temperature": resolved_temperature,
                },
            }
            if resolved_think is not None:
                payload["think"] = resolved_think

            try:
                response = await self._client.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                    timeout=self.timeout_seconds,
                )
                response.raise_for_status()
            except httpx.TimeoutException as exc:
                raise OllamaTimeoutError(
                    f"Ollama superó el timeout configurado de {self.timeout_seconds:.1f}s."
                ) from exc
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code if exc.response is not None else "unknown"
                raise OllamaResponseError(
                    f"Ollama devolvió un estado HTTP inesperado ({status_code}) en tool calling."
                ) from exc
            except httpx.RequestError as exc:
                raise OllamaConnectionError(
                    "No se pudo conectar con la instancia local de Ollama."
                ) from exc

            try:
                data = response.json()
            except ValueError as exc:
                raise OllamaResponseError("Respuesta JSON inválida desde Ollama.") from exc

            message = data.get("message") if isinstance(data, dict) else None
            if not isinstance(message, dict):
                raise OllamaResponseError("Ollama devolvió un payload sin campo message.")

            tool_calls = message.get("tool_calls") or []
            if tool_calls and isinstance(tool_calls, list):
                messages.append(
                    {
                        "role": "assistant",
                        "content": str(message.get("content") or ""),
                        "tool_calls": tool_calls,
                    }
                )
                for call in tool_calls:
                    fn = call.get("function") if isinstance(call, dict) else None
                    if not isinstance(fn, dict):
                        continue
                    tool_name = str(fn.get("name") or "").strip()
                    raw_args = fn.get("arguments")
                    if isinstance(raw_args, str):
                        try:
                            parsed_args = json.loads(raw_args)
                        except ValueError:
                            parsed_args = {}
                    elif isinstance(raw_args, dict):
                        parsed_args = raw_args
                    else:
                        parsed_args = {}
                    tool_result = await tool_executor(tool_name, parsed_args)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": tool_name,
                            "content": str(tool_result),
                        }
                    )
                if should_stop is not None and should_stop():
                    return ""
                continue

            content = message.get("content")
            if isinstance(content, str) and content.strip():
                cleaned_content = content.strip()
                if data.get("done_reason") == "length":
                    return _clean_truncated_response(cleaned_content)
                return cleaned_content
            return ""

        return ""

    async def check_health(self, timeout_seconds: float = 2.0) -> bool:
        """Non-blocking lightweight connectivity check against Ollama GET /api/tags."""
        if self._closed:
            return False
        try:
            response = await self._client.get(
                f"{self.base_url}/api/tags",
                timeout=timeout_seconds,
            )
            return response.status_code == 200
        except Exception as exc:
            logger.warning(f"Comprobación de salud de Ollama falló: {exc}")
            return False

    async def aclose(self) -> None:
        """Close the underlying async HTTP client pool."""
        if self._closed:
            return
        self._closed = True
        if self._owns_client:
            await self._client.aclose()

    def close(self) -> None:
        """Synchronous close hook for LLMClient protocol compatibility."""
        self._closed = True


class DeterministicLLMClient:
    """LLMClient adapter that forces ``temperature=0.0`` for deterministic callers.

    The adapter preserves the provider abstraction: when the wrapped client's
    ``generate`` accepts a ``temperature`` override (as ``OllamaLLMClient`` does),
    it is passed explicitly; otherwise the client is called unchanged.
    """

    def __init__(self, client: LLMClient) -> None:
        self._client = client
        self._supports_temperature = _accepts_temperature_override(client)
        self._supports_tools = callable(getattr(client, "generate_with_tools", None))

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        if self._supports_temperature:
            return await self._client.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.0,  # type: ignore[call-arg]
            )
        return await self._client.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )

    @property
    def supports_tools(self) -> bool:
        return self._supports_tools

    async def generate_with_tools(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        tools: list[dict[str, Any]],
        tool_executor: Callable[[str, dict[str, Any]], Awaitable[str]],
        max_tool_rounds: int = 3,
        should_stop: Callable[[], bool] | None = None,
    ) -> str:
        if not self._supports_tools:
            raise NotImplementedError("El cliente LLM subyacente no soporta generate_with_tools.")
        fn = getattr(self._client, "generate_with_tools")
        return await fn(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            tools=tools,
            tool_executor=tool_executor,
            max_tool_rounds=max_tool_rounds,
            temperature=0.0,
            should_stop=should_stop,
        )

    def close(self) -> None:
        """Delegate resource release to the wrapped client."""
        self._client.close()


def _accepts_temperature_override(client: object) -> bool:
    """Return True when ``client.generate`` accepts a ``temperature`` keyword."""
    generate = getattr(client, "generate", None)
    if generate is None:
        return False
    try:
        parameters = inspect.signature(generate).parameters
    except (TypeError, ValueError):
        return False
    return "temperature" in parameters
