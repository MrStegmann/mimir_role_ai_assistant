"""Async HTTP client for communicating directly with a local Ollama POST /api/chat endpoint."""

from __future__ import annotations

from collections.abc import Sequence
import re
from typing import Literal
from urllib.parse import urlparse

import httpx
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

SESSION_KEY_PATTERN = re.compile(
    r"^(discord:thread:[A-Za-z0-9_-]+(?::[A-Za-z0-9_-]+)?|discord:dm:[A-Za-z0-9_-]+(?::[A-Za-z0-9_-]+)?)$"
)
MAX_QUERY_LENGTH = 4000
DEFAULT_SYSTEM_PROMPT = (
    "Eres DMAI, un asistente de rol amigable y claro para jugadores. "
    "Responde en español de forma útil, concisa y estructurada."
)
TRUNCATION_NOTICE = (
    "\n\n*(Nota: la respuesta alcanzó el límite de longitud del modelo y podría estar incompleta.)*"
)
_DANGLING_TAIL_RE = re.compile(r"\n+(?:[-*•]\s*|#{1,6}\s*|\*\*[^*\n]+:\*\*\s*)$")


def _clean_truncated_response(text: str) -> str:
    """Remove dangling empty list items or headings left by a length-truncated generation."""
    cleaned = text.strip()
    cleaned = _DANGLING_TAIL_RE.sub("", cleaned).rstrip()
    return f"{cleaned}{TRUNCATION_NOTICE}"


class OllamaClientError(Exception):
    """Typed exception carrying a user-friendly Spanish error message and diagnostic reason."""

    def __init__(
        self,
        user_message: str,
        reason: str = "service_error",
        status_code: int | None = None,
    ) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.reason = reason
        self.status_code = status_code


class OllamaTimeoutError(OllamaClientError):
    """Raised when Ollama exceeds OLLAMA_TIMEOUT_SECONDS."""

    def __init__(
        self,
        user_message: str = (
            "⏳ La consulta superó el tiempo máximo de espera del asistente. "
            "Por favor, inténtalo de nuevo en unos momentos."
        ),
    ) -> None:
        super().__init__(user_message=user_message, reason="timeout", status_code=None)


class OllamaModelNotFoundError(OllamaClientError):
    """Raised when Ollama responds with HTTP 404 (configured model not available)."""

    def __init__(
        self,
        user_message: str = (
            "⚠️ El modelo configurado para el asistente no está disponible en este momento. "
            "Avisa a un administrador o inténtalo de nuevo más tarde."
        ),
    ) -> None:
        super().__init__(user_message=user_message, reason="model_not_found", status_code=404)


class OllamaRateLimitError(OllamaClientError):
    """Raised when Ollama responds with HTTP 429 Too Many Requests."""

    def __init__(
        self,
        user_message: str = (
            "⚠️ El asistente está recibiendo demasiadas consultas en este momento. "
            "Por favor, espera unos instantes y vuelve a intentarlo."
        ),
    ) -> None:
        super().__init__(user_message=user_message, reason="rate_limit", status_code=429)


class OllamaConnectionError(OllamaClientError):
    """Raised on network/connection errors when reaching the local Ollama service."""

    def __init__(
        self,
        user_message: str = (
            "⚠️ El servicio local del asistente no está disponible temporalmente. "
            "Puedes enviar tu siguiente consulta en cuanto vuelva a estar operativo."
        ),
    ) -> None:
        super().__init__(user_message=user_message, reason="connection_error", status_code=None)


class OllamaServiceError(OllamaClientError):
    """Raised on HTTP 4xx/5xx or malformed JSON responses from Ollama."""

    def __init__(
        self,
        user_message: str = (
            "⚠️ El servicio del asistente produjo un error temporal al procesar tu consulta. "
            "Por favor, inténtalo de nuevo en unos momentos."
        ),
        reason: str = "service_error",
        status_code: int | None = None,
    ) -> None:
        super().__init__(user_message=user_message, reason=reason, status_code=status_code)


class OllamaEmptyResponseError(OllamaClientError):
    """Raised when Ollama returns HTTP 200 with empty or whitespace-only assistant content."""

    def __init__(
        self,
        user_message: str = (
            "⚠️ El asistente devolvió una respuesta vacía. "
            "Por favor, reformula tu consulta o inténtalo de nuevo."
        ),
    ) -> None:
        super().__init__(user_message=user_message, reason="empty_response", status_code=None)


class OllamaChatMessage(BaseModel):
    """Single message turn sent to Ollama /api/chat."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["system", "user", "assistant"]
    content: str = Field(..., min_length=1)

    @field_validator("content", mode="before")
    @classmethod
    def _validate_content(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("content debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("content no puede estar vacío.")
        return cleaned


class OllamaChatRequest(BaseModel):
    """Request payload matching Ollama POST /api/chat with stream=false."""

    model_config = ConfigDict(extra="forbid")

    model: str = Field(..., min_length=1)
    messages: list[OllamaChatMessage] = Field(..., min_length=1)
    stream: Literal[False] = False
    think: bool | None = None
    options: dict[str, float] | None = None

    @field_validator("model", mode="before")
    @classmethod
    def _validate_model(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("model debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("model no puede estar vacío.")
        return cleaned


class OllamaResponseMessage(BaseModel):
    """Assistant message object returned by Ollama /api/chat."""

    model_config = ConfigDict(extra="ignore")

    role: str = "assistant"
    content: str = ""


class OllamaChatResponse(BaseModel):
    """Response payload from Ollama POST /api/chat (ignores extra telemetry fields)."""

    model_config = ConfigDict(extra="ignore")

    model: str | None = None
    message: OllamaResponseMessage
    done: bool = True
    done_reason: str | None = None


class GuardedContextPayload(BaseModel):
    """Validated context and guardrail decision returned by api-agent POST /agent/context."""

    model_config = ConfigDict(extra="ignore")

    session_key: str
    intent: str
    decision: str
    allow_llm: bool
    cutoff_message: str | None = None
    system_prompt: str | None = None
    user_prompt: str | None = None
    rewritten_query: str | None = None
    sources: list[str] = Field(default_factory=list)
    persistence_available: bool = True


class OllamaClient:
    """Shared httpx.AsyncClient wrapper for POST {OLLAMA_BASE_URL}/api/chat with typed error mapping."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float = 120.0,
        temperature: float | None = None,
        think: bool | None = None,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        cleaned_url = base_url.strip()
        if not cleaned_url or any(ch.isspace() for ch in cleaned_url):
            raise ValueError("base_url es obligatorio y debe ser una URL válida sin espacios.")
        parsed = urlparse(cleaned_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("base_url debe comenzar con http:// o https:// e incluir un host.")

        cleaned_model = model.strip()
        if not cleaned_model:
            raise ValueError("model es obligatorio y no puede estar vacío.")

        if timeout_seconds <= 0.0:
            raise ValueError("timeout_seconds debe ser mayor que 0.")
        if temperature is not None and not (0.0 <= temperature <= 1.0):
            raise ValueError("temperature debe estar entre 0.0 y 1.0.")
        if think is not None and not isinstance(think, bool):
            raise ValueError("think debe ser un booleano (true/false) o None.")

        cleaned_prompt = system_prompt.strip()
        if not cleaned_prompt:
            raise ValueError("system_prompt no puede estar vacío.")

        self.base_url = cleaned_url.rstrip("/")
        self.model = cleaned_model
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature
        self.think = think
        self.system_prompt = cleaned_prompt
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout_seconds),
        )

    async def fetch_guarded_context(
        self,
        *,
        context_api_url: str,
        session_key: str,
        query: str,
        recent_history: Sequence[OllamaChatMessage] = (),
        timeout_seconds: float = 60.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> GuardedContextPayload:
        """Call POST /agent/context to retrieve RAG context and anti-hallucination guardrails."""
        target = f"{context_api_url.rstrip('/')}/agent/context"
        payload: dict[str, object] = {"session_key": session_key, "query": query}
        clean_history: list[dict[str, str]] = []
        for turn in list(recent_history)[-4:]:
            if turn.role not in ("user", "assistant"):
                continue
            cleaned_content = turn.content.strip()
            if "Fuentes del manual:" in cleaned_content:
                cleaned_content = cleaned_content.split("Fuentes del manual:", 1)[0].rstrip()
            if cleaned_content:
                clean_history.append({"role": turn.role, "content": cleaned_content})
        if clean_history:
            payload["recent_history"] = clean_history
        try:
            if http_client is not None:
                response = await http_client.post(
                    target,
                    json=payload,
                )
            else:
                async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds)) as client:
                    response = await client.post(
                        target,
                        json=payload,
                    )
            response.raise_for_status()
            return GuardedContextPayload.model_validate(response.json())
        except httpx.TimeoutException as exc:
            logger.warning(
                f"Timeout ({timeout_seconds}s) consultando contexto RAG en {target} "
                f"para {session_key}: {exc}"
            )
            raise OllamaTimeoutError() from exc
        except httpx.RequestError as exc:
            logger.error(
                f"Error de conexión consultando contexto RAG en {target} "
                f"para {session_key}: {exc}"
            )
            raise OllamaConnectionError() from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            logger.error(
                f"Error HTTP {status} desde contexto RAG en {target} "
                f"para {session_key}: {exc.response.text}"
            )
            raise OllamaServiceError(reason="context_error", status_code=status) from exc
        except (ValueError, ValidationError) as exc:
            logger.error(
                f"Respuesta inválida desde contexto RAG en {target} "
                f"para {session_key}: {exc}"
            )
            raise OllamaServiceError(reason="context_error", status_code=None) from exc

    async def chat(
        self,
        *,
        session_key: str,
        user_message: str,
        history: Sequence[OllamaChatMessage] = (),
        system_prompt_override: str | None = None,
        think: bool | None = None,
    ) -> OllamaChatResponse:
        """Send a validated chat request to POST /api/chat with isolated session history."""
        cleaned_session_key = session_key.strip()
        if not SESSION_KEY_PATTERN.match(cleaned_session_key):
            raise ValueError(
                "session_key debe cumplir el patrón discord:thread:<id> o discord:dm:<id>."
            )

        cleaned_message = user_message.strip()
        if not cleaned_message:
            raise ValueError("La consulta no puede estar vacía.")
        if system_prompt_override is None and len(cleaned_message) > MAX_QUERY_LENGTH:
            logger.warning(
                f"Consulta en sesión {cleaned_session_key} excede {MAX_QUERY_LENGTH} caracteres "
                f"({len(cleaned_message)}); truncando a {MAX_QUERY_LENGTH}."
            )
            cleaned_message = cleaned_message[:MAX_QUERY_LENGTH]

        effective_system_prompt = (
            system_prompt_override.strip()
            if system_prompt_override and system_prompt_override.strip()
            else self.system_prompt
        )
        messages: list[OllamaChatMessage] = [
            OllamaChatMessage(role="system", content=effective_system_prompt)
        ]
        for turn in history:
            if turn.role in ("user", "assistant"):
                messages.append(
                    OllamaChatMessage(role=turn.role, content=turn.content)
                )
        messages.append(OllamaChatMessage(role="user", content=cleaned_message))

        resolved_think = self.think if think is None else think
        if resolved_think is not None and not isinstance(resolved_think, bool):
            raise ValueError("think debe ser un booleano (true/false) o None.")

        request_payload = OllamaChatRequest(
            model=self.model,
            messages=messages,
            stream=False,
            think=resolved_think,
            options={"temperature": self.temperature} if self.temperature is not None else None,
        )

        try:
            response = await self._client.post(
                "/api/chat",
                json=request_payload.model_dump(mode="json", exclude_none=True),
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.warning(
                f"Timeout ({self.timeout_seconds}s) consultando Ollama "
                f"(model={self.model}) para {cleaned_session_key}: {exc}"
            )
            raise OllamaTimeoutError() from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            if status_code == 404:
                logger.error(
                    f"Modelo de Ollama no encontrado (HTTP 404, model={self.model}) "
                    f"para {cleaned_session_key}"
                )
                raise OllamaModelNotFoundError() from exc
            if status_code == 429:
                logger.warning(
                    f"Rate limit (429) de Ollama (model={self.model}) para {cleaned_session_key}"
                )
                raise OllamaRateLimitError() from exc
            logger.error(
                f"Error HTTP {status_code} desde Ollama (model={self.model}) "
                f"para {cleaned_session_key}: {exc.response.text}"
            )
            raise OllamaServiceError(
                reason=f"http_{status_code}",
                status_code=status_code,
            ) from exc
        except httpx.RequestError as exc:
            logger.error(
                f"Error de conexión contactando Ollama (model={self.model}) "
                f"para {cleaned_session_key}: {exc}"
            )
            raise OllamaConnectionError() from exc

        try:
            raw_data = response.json()
            parsed_response = OllamaChatResponse.model_validate(raw_data)
        except (ValueError, ValidationError) as exc:
            logger.error(
                f"Respuesta JSON inválida de Ollama (model={self.model}) "
                f"para {cleaned_session_key}: {exc}"
            )
            raise OllamaServiceError(
                reason="invalid_response",
                status_code=response.status_code,
            ) from exc

        if not parsed_response.message.content.strip():
            logger.warning(
                f"Ollama devolvió una respuesta vacía (model={self.model}) "
                f"para {cleaned_session_key}"
            )
            raise OllamaEmptyResponseError()

        if parsed_response.done_reason == "length":
            logger.warning(
                f"Respuesta de Ollama truncada por límite de longitud (done_reason='length', "
                f"model={self.model}) para {cleaned_session_key}"
            )
            parsed_response = parsed_response.model_copy(
                update={
                    "message": parsed_response.message.model_copy(
                        update={"content": _clean_truncated_response(parsed_response.message.content)}
                    )
                }
            )

        return parsed_response

    async def aclose(self) -> None:
        """Close the underlying httpx.AsyncClient if owned by this instance."""
        if self._owns_client:
            await self._client.aclose()
