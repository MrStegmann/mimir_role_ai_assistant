"""Typed async HTTP client for api-agent (/agent/query, campaigns, and notes)."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_QUERY_CHARS = 4000


class AgentClientError(Exception):
    """Base typed error for api-agent communication failures with friendly user message."""

    def __init__(
        self,
        message: str,
        *,
        user_message: str,
        reason: str,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.user_message = user_message
        self.reason = reason
        self.status_code = status_code


class AgentTimeoutError(AgentClientError):
    def __init__(self, message: str = "Timeout esperando respuesta de api-agent.") -> None:
        super().__init__(
            message,
            user_message=(
                "⏳ El asistente está tardando más de lo esperado en responder. "
                "Por favor, inténtalo de nuevo en unos instantes."
            ),
            reason="timeout",
        )


class AgentConnectionError(AgentClientError):
    def __init__(self, message: str = "No se pudo conectar con api-agent.") -> None:
        super().__init__(
            message,
            user_message=(
                "⚠️ No pude conectar con el servicio del asistente en este momento. "
                "Inténtalo de nuevo más tarde."
            ),
            reason="connection_error",
        )


class AgentServiceError(AgentClientError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(
            message,
            user_message=(
                "⚠️ El servicio del asistente tuvo un problema temporal al procesar tu consulta. "
                "Por favor, inténtalo de nuevo."
            ),
            reason="service_error",
            status_code=status_code,
        )


class AgentEmptyResponseError(AgentClientError):
    def __init__(self, message: str = "api-agent devolvió una respuesta vacía.") -> None:
        super().__init__(
            message,
            user_message=(
                "⚠️ El asistente devolvió una respuesta vacía. "
                "Por favor, reformula tu consulta e inténtalo de nuevo."
            ),
            reason="empty_response",
        )


class AgentQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_key: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1, max_length=MAX_QUERY_CHARS)
    user_id: str | None = Field(default=None, max_length=64)

    @field_validator("user_id", mode="before")
    @classmethod
    def _normalize_user_id(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        if not cleaned or cleaned.lower() == "none":
            return None
        return cleaned

    @field_validator("query", mode="before")
    @classmethod
    def _clean_query(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("query debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query no puede estar vacía.")
        return cleaned[:MAX_QUERY_CHARS]


class AgentQueryResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    session_key: str
    response: str
    intent: str = "rules_query"
    decision: str = "llm_generated"
    sources: list[str] = Field(default_factory=list)
    llm_invoked: bool = True
    persistence_available: bool = True
    next_suggested_step: str | None = None


class AgentClient:
    """Async httpx client for unified communication with api-agent."""

    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: float = 120.0,
        service_token: str = "",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        cleaned = (base_url or "").strip()
        parsed = urlparse(cleaned)
        if not cleaned or parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("AGENT_API_URL debe ser una URL válida con esquema http:// o https:// y host.")
        self.base_url = cleaned.rstrip("/")
        self.timeout_seconds = float(timeout_seconds)
        self.service_token = (service_token or "").strip()
        self._owns_client = http_client is None
        self._http_client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds, connect=5.0)
        )

    def _auth_headers(self) -> dict[str, str]:
        if self.service_token:
            return {"X-Agent-Service-Token": self.service_token}
        return {}

    def _sanitized_endpoint(self, path: str) -> str:
        parsed = urlparse(self.base_url)
        host = parsed.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        port = f":{parsed.port}" if parsed.port is not None else ""
        return f"{parsed.scheme}://{host}{port}{path}"

    async def aclose(self) -> None:
        if self._owns_client:
            await self._http_client.aclose()

    async def query(
        self,
        *,
        session_key: str,
        query: str,
        user_id: str | None = None,
    ) -> AgentQueryResponse:
        req = AgentQueryRequest(session_key=session_key, query=query, user_id=user_id)
        endpoint = self._sanitized_endpoint("/agent/query")
        try:
            resp = await self._http_client.post(
                f"{self.base_url}/agent/query",
                json=req.model_dump(mode="json", exclude_none=True),
                headers=self._auth_headers(),
                timeout=self.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            error_type = type(exc).__name__
            logger.warning(
                f"Timeout conectando con api-agent "
                f"(endpoint={endpoint}, error_type={error_type}, detail={exc})"
            )
            raise AgentTimeoutError(f"{error_type} en {endpoint}: {exc}") from exc
        except httpx.RequestError as exc:
            error_type = type(exc).__name__
            logger.warning(
                f"Error de conexión con api-agent "
                f"(endpoint={endpoint}, error_type={error_type}, detail={exc})"
            )
            raise AgentConnectionError(f"{error_type} conectando con {endpoint}: {exc}") from exc

        if resp.status_code >= 400:
            raise AgentServiceError(
                f"HTTP {resp.status_code} desde api-agent",
                status_code=resp.status_code,
            )
        try:
            data = AgentQueryResponse.model_validate(resp.json())
        except Exception as exc:
            raise AgentServiceError(f"Respuesta inválida de api-agent: {exc}") from exc

        if not data.response.strip():
            raise AgentEmptyResponseError()
        return data

    async def report_error(
        self,
        *,
        message: str,
        detail: str | None = None,
        session_key: str | None = None,
        user_id: str | None = None,
        error_code: str | None = None,
        origin: str = "error_discord_bot",
        timeout_seconds: float = 3.0,
    ) -> bool:
        """Fire-and-forget sanitized error reporter to POST /telemetry/events; never raises."""
        payload: dict[str, Any] = {
            "origin": origin,
            "source": "discord",
            "message": (message or "Error operativo en discord-bot")[:8000],
        }
        if detail:
            payload["detail"] = detail[:16000]
        if session_key:
            payload["session_key"] = session_key[:200]
        if user_id:
            payload["user_id"] = str(user_id)[:128]
        if error_code:
            payload["error_code"] = str(error_code)[:100]

        try:
            resp = await self._http_client.post(
                f"{self.base_url}/telemetry/events",
                json=payload,
                headers=self._auth_headers(),
                timeout=timeout_seconds,
            )
            return 200 <= resp.status_code < 300
        except Exception as exc:
            logger.debug(
                f"No se pudo reportar error de telemetría a api-agent (ignorado): {type(exc).__name__}"
            )
            return False

    async def create_campaign(
        self,
        *,
        owner_user_id: str,
        session_key: str,
        title: str,
        description: str = "",
    ) -> dict[str, Any]:
        resp = await self._http_client.post(
            f"{self.base_url}/agent/campaigns",
            json={
                "owner_user_id": owner_user_id,
                "session_key": session_key,
                "title": title,
                "description": description,
            },
            headers=self._auth_headers(),
            timeout=self.timeout_seconds,
        )
        if resp.status_code >= 400:
            raise AgentServiceError(f"HTTP {resp.status_code} creando campaña", status_code=resp.status_code)
        return dict(resp.json())

    async def list_campaigns(self, *, owner_user_id: str) -> list[dict[str, Any]]:
        resp = await self._http_client.get(
            f"{self.base_url}/agent/campaigns",
            params={"owner_user_id": owner_user_id},
            headers=self._auth_headers(),
            timeout=self.timeout_seconds,
        )
        if resp.status_code >= 400:
            raise AgentServiceError(f"HTTP {resp.status_code} listando campañas", status_code=resp.status_code)
        return list(resp.json())

    async def create_note(
        self,
        *,
        owner_user_id: str,
        session_key: str,
        title: str,
        content: str,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        resp = await self._http_client.post(
            f"{self.base_url}/agent/notes",
            json={
                "owner_user_id": owner_user_id,
                "session_key": session_key,
                "title": title,
                "content": content,
                "tags": tags or [],
            },
            headers=self._auth_headers(),
            timeout=self.timeout_seconds,
        )
        if resp.status_code >= 400:
            raise AgentServiceError(f"HTTP {resp.status_code} guardando nota", status_code=resp.status_code)
        return dict(resp.json())

    async def list_notes(self, *, owner_user_id: str, query: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, str] = {"owner_user_id": owner_user_id}
        if query:
            params["query"] = query
        resp = await self._http_client.get(
            f"{self.base_url}/agent/notes",
            params=params,
            headers=self._auth_headers(),
            timeout=self.timeout_seconds,
        )
        if resp.status_code >= 400:
            raise AgentServiceError(f"HTTP {resp.status_code} listando notas", status_code=resp.status_code)
        return list(resp.json())


__all__ = [
    "AgentClient",
    "AgentClientError",
    "AgentConnectionError",
    "AgentEmptyResponseError",
    "AgentQueryRequest",
    "AgentQueryResponse",
    "AgentServiceError",
    "AgentTimeoutError",
]
