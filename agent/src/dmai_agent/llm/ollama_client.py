"""Async HTTP client for local Ollama inference via POST /api/chat."""

from __future__ import annotations

import inspect
import json
import re
import uuid
from typing import Any, Awaitable, Callable, Protocol, runtime_checkable
from urllib.parse import urlparse

import httpx
from loguru import logger

from dmai_agent.observability.query_log import build_harness_event

TRUNCATION_NOTICE = (
    "\n\n*(Nota: la respuesta alcanzó el límite de longitud del modelo y podría estar incompleta.)*"
)
MAX_OLLAMA_NUM_CTX = 8192
_ALLOWED_OLLAMA_OPTIONS = frozenset({"num_predict", "repeat_penalty", "top_k", "top_p", "num_ctx"})
_DANGLING_TAIL_RE = re.compile(r"\n+(?:[-*•]\s*|#{1,6}\s*|\*\*[^*\n]+:\*\*\s*)$")
_HTTP_ERROR_EXCERPT_MAX_CHARS = 400


def _format_http_error_excerpt(response: httpx.Response | None) -> str:
    """Return a bounded, whitespace-collapsed excerpt of an HTTP error response body."""
    if response is None:
        return ""
    try:
        raw_text = response.text
    except Exception:  # noqa: BLE001
        return ""
    collapsed = " ".join(str(raw_text or "").split())
    if len(collapsed) <= _HTTP_ERROR_EXCERPT_MAX_CHARS:
        return collapsed
    return collapsed[:_HTTP_ERROR_EXCERPT_MAX_CHARS] + "…"


def _messages_char_count(messages: list[dict[str, Any]]) -> int:
    """Return approximate character count of messages without logging raw prompt text."""
    return sum(len(str(msg.get("content") or "")) for msg in messages if isinstance(msg, dict))


def _build_ollama_options(
    temperature: float,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build validated Ollama ``options`` dict without mutating ``num_ctx`` needlessly."""
    resolved: dict[str, Any] = {"temperature": temperature}
    if not options:
        return resolved

    for key, value in options.items():
        if value is None:
            continue
        if key == "temperature":
            continue
        if key not in _ALLOWED_OLLAMA_OPTIONS:
            raise ValueError(f"Opción de Ollama no soportada: {key}.")
        if key == "num_ctx":
            if isinstance(value, bool) or not isinstance(value, int) or not (1 <= value <= MAX_OLLAMA_NUM_CTX):
                raise ValueError(
                    f"options.num_ctx debe ser un entero entre 1 y {MAX_OLLAMA_NUM_CTX}."
                )
            resolved[key] = value
        elif key in ("num_predict", "top_k"):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"options.{key} debe ser un entero >= 1.")
            resolved[key] = value
        elif key == "top_p":
            val = float(value)
            if not (0.0 < val <= 1.0):
                raise ValueError("options.top_p debe estar en (0.0, 1.0].")
            resolved[key] = val
        elif key == "repeat_penalty":
            val = float(value)
            if val <= 0.0:
                raise ValueError("options.repeat_penalty debe ser > 0.0.")
            resolved[key] = val
    return resolved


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


class OllamaTruncatedError(OllamaResponseError):
    """Raised when a structured (``format``) Ollama response stops with ``done_reason='length'``."""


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
        options: dict[str, Any] | None = None,
        format: str | dict[str, Any] | None = None,
    ) -> str:
        """Send system and user prompts to Ollama POST /api/chat with stream=False.

        ``temperature``, ``think``, ``options``, and ``format`` allow Python callers
        to apply task-specific inference profiles without mutating the shared client.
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
            "options": _build_ollama_options(resolved_temperature, options),
        }
        if resolved_think is not None:
            payload["think"] = resolved_think
        if format is not None:
            payload["format"] = format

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
            error_excerpt = _format_http_error_excerpt(exc.response)
            logger.error(
                "Error HTTP desde Ollama /api/chat",
                status_code=status_code,
                model=self.model,
                response_excerpt=error_excerpt,
                prompt_chars=_messages_char_count(payload["messages"]),
                options=payload.get("options"),
                has_format=format is not None,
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
                has_format=format is not None,
            )
            if format is not None:
                raise OllamaTruncatedError(
                    "La respuesta estructurada de Ollama alcanzó el límite de longitud (done_reason='length')."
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
        options: dict[str, Any] | None = None,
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
        resolved_options = _build_ollama_options(resolved_temperature, options)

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
                "options": resolved_options,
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
                error_excerpt = _format_http_error_excerpt(exc.response)
                logger.error(
                    "Error HTTP desde Ollama /api/chat en tool calling",
                    status_code=status_code,
                    model=self.model,
                    response_excerpt=error_excerpt,
                    prompt_chars=_messages_char_count(messages),
                    options=resolved_options,
                )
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
                    raw_id = call.get("id") if isinstance(call, dict) else None
                    tool_call_id = (
                        str(raw_id).strip() if raw_id is not None and str(raw_id).strip() else uuid.uuid4().hex
                    )
                    tool_name = str(fn.get("name") or "").strip()
                    raw_args = fn.get("arguments")
                    invalid_args = False
                    if isinstance(raw_args, str):
                        try:
                            loaded = json.loads(raw_args)
                        except ValueError:
                            invalid_args = True
                            parsed_args: Any = None
                        else:
                            if not isinstance(loaded, dict):
                                invalid_args = True
                                parsed_args = None
                            else:
                                parsed_args = loaded
                    elif raw_args is None:
                        parsed_args = {}
                    elif isinstance(raw_args, dict):
                        parsed_args = raw_args
                    else:
                        invalid_args = True
                        parsed_args = None

                    if invalid_args:
                        evt = build_harness_event(
                            event="tool_execution",
                            failure_type="structural",
                            layer="tool_guard",
                            reason="invalid_tool_args",
                            tool_call_id=tool_call_id,
                            tool_name=tool_name,
                        )
                        logger.bind(**evt).warning("Tool call rejected due to malformed arguments")
                        tool_result = json.dumps(
                            {
                                "error": "invalid_arguments",
                                "tool_call_id": tool_call_id,
                                "tool_name": tool_name,
                                "details": "Argumentos de herramienta malformados o no son un objeto JSON.",
                                "rows": [],
                            },
                            ensure_ascii=False,
                        )
                    elif _accepts_kwarg(tool_executor_obj := tool_executor, "__call__", "tool_call_id") or (
                        "tool_call_id" in (inspect.signature(tool_executor_obj).parameters if callable(tool_executor_obj) else {})
                    ):
                        tool_result = await tool_executor(tool_name, parsed_args, tool_call_id=tool_call_id)  # type: ignore[call-arg]
                    else:
                        tool_result = await tool_executor(tool_name, parsed_args)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call_id,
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
    """LLMClient adapter that defaults ``temperature=0.0`` when unspecified.

    When a caller explicitly passes ``temperature``, ``think``, or ``options``
    (e.g. a conversational profile in ``generate_draft``), those values are
    preserved and forwarded to the wrapped client instead of being overridden.
    """

    def __init__(self, client: LLMClient) -> None:
        self._client = client
        self._supports_temperature = _accepts_kwarg(client, "generate", "temperature")
        self._supports_think = _accepts_kwarg(client, "generate", "think")
        self._supports_options = _accepts_kwarg(client, "generate", "options")
        self._supports_format = _accepts_kwarg(client, "generate", "format")
        self._supports_tools = callable(getattr(client, "generate_with_tools", None))

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        think: bool | None = None,
        options: dict[str, Any] | None = None,
        format: str | dict[str, Any] | None = None,
    ) -> str:
        resolved_temperature = 0.0 if temperature is None else float(temperature)
        kwargs: dict[str, Any] = {}
        if self._supports_temperature:
            kwargs["temperature"] = resolved_temperature
        if self._supports_think and think is not None:
            kwargs["think"] = think
        if self._supports_options and options is not None:
            kwargs["options"] = options
        if self._supports_format and format is not None:
            kwargs["format"] = format
        return await self._client.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            **kwargs,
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
        temperature: float | None = None,
        think: bool | None = None,
        options: dict[str, Any] | None = None,
        should_stop: Callable[[], bool] | None = None,
    ) -> str:
        if not self._supports_tools:
            raise NotImplementedError("El cliente LLM subyacente no soporta generate_with_tools.")
        fn = getattr(self._client, "generate_with_tools")
        resolved_temperature = 0.0 if temperature is None else float(temperature)
        kwargs: dict[str, Any] = {}
        if _accepts_kwarg(self._client, "generate_with_tools", "temperature"):
            kwargs["temperature"] = resolved_temperature
        if think is not None and _accepts_kwarg(self._client, "generate_with_tools", "think"):
            kwargs["think"] = think
        if options is not None and _accepts_kwarg(self._client, "generate_with_tools", "options"):
            kwargs["options"] = options
        return await fn(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            tools=tools,
            tool_executor=tool_executor,
            max_tool_rounds=max_tool_rounds,
            should_stop=should_stop,
            **kwargs,
        )

    def close(self) -> None:
        """Delegate resource release to the wrapped client."""
        self._client.close()


def _accepts_kwarg(client: object, method_name: str, kwarg_name: str) -> bool:
    """Return True when ``client.<method_name>`` accepts ``kwarg_name`` or ``**kwargs``."""
    method = getattr(client, method_name, None)
    if method is None:
        return False
    try:
        parameters = inspect.signature(method).parameters
    except (TypeError, ValueError):
        return False
    if kwarg_name in parameters:
        return True
    return any(p.kind == inspect.Parameter.VAR_KEYWORD for p in parameters.values())


async def call_llm_generate(
    llm_client: Any,
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float | None = None,
    think: bool | None = None,
    options: dict[str, Any] | None = None,
    format: str | dict[str, Any] | None = None,
) -> str:
    """Invoke ``llm_client.generate`` passing only the optional kwargs it accepts."""
    kwargs: dict[str, Any] = {}
    if temperature is not None and _accepts_kwarg(llm_client, "generate", "temperature"):
        kwargs["temperature"] = temperature
    if think is not None and _accepts_kwarg(llm_client, "generate", "think"):
        kwargs["think"] = think
    if options is not None and _accepts_kwarg(llm_client, "generate", "options"):
        kwargs["options"] = options
    if format is not None and _accepts_kwarg(llm_client, "generate", "format"):
        kwargs["format"] = format
    return await llm_client.generate(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        **kwargs,
    )


async def call_llm_generate_with_tools(
    llm_client: Any,
    system_prompt: str,
    user_prompt: str,
    *,
    tools: list[dict[str, Any]],
    tool_executor: Callable[[str, dict[str, Any]], Awaitable[str]],
    max_tool_rounds: int = 3,
    temperature: float | None = None,
    think: bool | None = None,
    options: dict[str, Any] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> str:
    """Invoke ``llm_client.generate_with_tools`` passing only accepted inference kwargs."""
    kwargs: dict[str, Any] = {}
    if temperature is not None and _accepts_kwarg(llm_client, "generate_with_tools", "temperature"):
        kwargs["temperature"] = temperature
    if think is not None and _accepts_kwarg(llm_client, "generate_with_tools", "think"):
        kwargs["think"] = think
    if options is not None and _accepts_kwarg(llm_client, "generate_with_tools", "options"):
        kwargs["options"] = options
    return await llm_client.generate_with_tools(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        tools=tools,
        tool_executor=tool_executor,
        max_tool_rounds=max_tool_rounds,
        should_stop=should_stop,
        **kwargs,
    )
