"""Async HTTP client for communicating with the api-agent POST /agent/query endpoint."""

from __future__ import annotations

import re
from typing import Any

import httpx
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, field_validator

SESSION_KEY_PATTERN = re.compile(r"^(discord:thread:[A-Za-z0-9_-]+|discord:dm:[A-Za-z0-9_-]+)$")
MAX_QUERY_LENGTH = 4000


class AgentClientError(Exception):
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


class AgentTimeoutError(AgentClientError):
    """Raised when api-agent exceeds AGENT_API_TIMEOUT_SECONDS."""

    def __init__(
        self,
        user_message: str = (
            "⏳ La consulta superó el tiempo máximo de espera del asistente. "
            "Por favor, inténtalo de nuevo en unos momentos."
        ),
    ) -> None:
        super().__init__(user_message=user_message, reason="timeout", status_code=None)


class AgentRateLimitError(AgentClientError):
    """Raised when api-agent responds with HTTP 429 Too Many Requests."""

    def __init__(
        self,
        user_message: str = (
            "⚠️ El asistente está recibiendo demasiadas consultas en este momento. "
            "Por favor, espera unos instantes y vuelve a intentarlo."
        ),
    ) -> None:
        super().__init__(user_message=user_message, reason="rate_limit", status_code=429)


class AgentServiceError(AgentClientError):
    """Raised on HTTP 4xx/5xx or network connection errors when calling api-agent."""

    def __init__(
        self,
        user_message: str = (
            "⚠️ El servicio del asistente no está disponible temporalmente o produjo un error. "
            "Puedes enviar tu siguiente consulta en cuanto esté operativo."
        ),
        reason: str = "service_error",
        status_code: int | None = None,
    ) -> None:
        super().__init__(user_message=user_message, reason=reason, status_code=status_code)


class AgentQueryRequest(BaseModel):
    """Request payload matching api-agent POST /agent/query."""

    model_config = ConfigDict(extra="forbid")

    session_key: str = Field(
        ...,
        description="Clave de sesión en Discord: discord:thread:<id> o discord:dm:<id>.",
    )
    query: str = Field(
        ...,
        min_length=1,
        max_length=MAX_QUERY_LENGTH,
        description="Texto de la consulta del jugador (1..4000 caracteres).",
    )

    @field_validator("session_key", mode="before")
    @classmethod
    def _validate_session_key(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("session_key debe ser una cadena.")
        cleaned = value.strip()
        if not SESSION_KEY_PATTERN.match(cleaned):
            raise ValueError(
                "session_key debe cumplir el patrón discord:thread:<id> o discord:dm:<id>."
            )
        return cleaned

    @field_validator("query", mode="before")
    @classmethod
    def _validate_query(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("query debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query no puede estar vacía.")
        return cleaned


class AgentQueryResponse(BaseModel):
    """Response payload from api-agent POST /agent/query."""

    model_config = ConfigDict(extra="ignore")

    session_key: str
    response: str
    intent: str = "rules_query"
    decision: str = "rag_generate"
    sources: list[str] = Field(default_factory=list)
    max_score: float | None = None
    llm_invoked: bool = False
    persistence_available: bool = True
    character_sheet: dict[str, Any] | None = None
    next_suggested_step: str | None = None


class AgentClient:
    """Shared httpx.AsyncClient wrapper for POST /agent/query with 1..4000 char guard and typed error mapping."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 120.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.strip().rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout_seconds),
        )

    async def query(self, session_key: str, query_text: str) -> AgentQueryResponse:
        """Send a validated query to POST /agent/query, truncating >4000 char queries safely."""
        cleaned_query = query_text.strip()
        if not cleaned_query:
            raise ValueError("La consulta no puede estar vacía.")
        if len(cleaned_query) > MAX_QUERY_LENGTH:
            logger.warning(
                f"Consulta en sesión {session_key} excede {MAX_QUERY_LENGTH} caracteres "
                f"({len(cleaned_query)}); truncando a {MAX_QUERY_LENGTH}."
            )
            cleaned_query = cleaned_query[:MAX_QUERY_LENGTH]

        request_payload = AgentQueryRequest(session_key=session_key, query=cleaned_query)

        try:
            response = await self._client.post(
                "/agent/query",
                json=request_payload.model_dump(mode="json"),
            )
            response.raise_for_status()
            return AgentQueryResponse.model_validate(response.json())
        except httpx.TimeoutException as exc:
            logger.warning(
                f"Timeout ({self.timeout_seconds}s) consultando api-agent ({self.base_url}) para {session_key}: {exc}"
            )
            raise AgentTimeoutError() from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            if status_code == 429:
                logger.warning(
                    f"Rate limit (429) de api-agent ({self.base_url}) para {session_key}"
                )
                raise AgentRateLimitError() from exc
            logger.error(
                f"Error HTTP {status_code} desde api-agent ({self.base_url}) para {session_key}: {exc.response.text}"
            )
            raise AgentServiceError(
                reason=f"http_{status_code}",
                status_code=status_code,
            ) from exc
        except httpx.RequestError as exc:
            logger.error(
                f"Error de red contactando api-agent ({self.base_url}) para {session_key}: {exc}"
            )
            raise AgentServiceError(reason="network_error") from exc

    async def aclose(self) -> None:
        """Close the underlying httpx.AsyncClient if owned by this instance."""
        if self._owns_client:
            await self._client.aclose()
