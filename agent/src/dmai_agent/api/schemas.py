"""Pydantic v2 HTTP request/response schemas for the FastAPI agent endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from dmai_agent.graph.state import DecisionType, IntentType
from dmai_agent.persistence.schemas import (
    SESSION_KEY_PATTERN,
    Campaign,
    CharacterSheet,
    ConversationTurn,
    HistorySearchResult,
    SavedNote,
)


class AgentQueryRequest(BaseModel):
    """Request payload for POST /agent/query (uniform player profile)."""

    model_config = ConfigDict(extra="forbid")

    session_key: str = Field(
        ...,
        description="Clave única de sesión: discord:thread:<id>, discord:dm:<id> o admin:<session_id>.",
    )
    query: str = Field(..., min_length=1, max_length=4000, description="Consulta del jugador.")
    user_id: str | None = Field(default=None, max_length=64, description="Identificador opcional del jugador propietario.")

    @field_validator("session_key", mode="before")
    @classmethod
    def _validate_session_key(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("session_key debe ser una cadena.")
        cleaned = value.strip()
        if not SESSION_KEY_PATTERN.match(cleaned):
            raise ValueError(
                "session_key debe cumplir el patrón discord:thread:<id>, discord:dm:<id> o admin:<session_id>."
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
    """Response payload for POST /agent/query."""

    model_config = ConfigDict(extra="forbid")

    session_key: str
    response: str
    intent: IntentType
    decision: DecisionType
    sources: list[str] = Field(default_factory=list)
    max_score: float | None = None
    llm_invoked: bool
    persistence_available: bool = True
    character_sheet: CharacterSheet | None = None
    next_suggested_step: str | None = None


class CleanHistoryMessage(BaseModel):
    """Single clean (user or assistant) message passed to /agent/context for standalone query rewriting."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)

    @field_validator("content", mode="before")
    @classmethod
    def _validate_content(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("content debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("content no puede estar vacío.")
        return cleaned


class GuardedContextRequest(AgentQueryRequest):
    """Request payload for POST /agent/context with optional last 2-4 clean history messages."""

    recent_history: list[CleanHistoryMessage] | None = Field(default=None, max_length=4)


class GuardedContextResponse(BaseModel):
    """Response payload for POST /agent/context (dual-mode RAG + guardrails for direct Ollama consumers)."""

    model_config = ConfigDict(extra="forbid")

    session_key: str
    intent: IntentType
    decision: DecisionType
    allow_llm: bool
    cutoff_message: str | None = None
    system_prompt: str | None = None
    user_prompt: str | None = None
    rewritten_query: str | None = None
    sources: list[str] = Field(default_factory=list)
    max_score: float | None = None
    persistence_available: bool = True
    character_sheet: CharacterSheet | None = None
    next_suggested_step: str | None = None


class CharacterSheetResponse(BaseModel):
    """Response payload for GET /agent/sessions/{session_key}/character."""

    model_config = ConfigDict(extra="forbid")

    session_key: str
    character_sheet: CharacterSheet
    next_suggested_step: str
    persistence_available: bool = True


class HistorySearchRequest(BaseModel):
    """Request payload for POST /agent/sessions/{session_key}/history/search."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=1, max_length=500)
    limit: int = Field(default=5, ge=1, le=20)


class CampaignCreateRequest(BaseModel):
    """Request payload for POST /agent/campaigns."""

    model_config = ConfigDict(extra="forbid")

    owner_user_id: str = Field(..., min_length=1, max_length=64)
    session_key: str
    title: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)


class CampaignUpdateRequest(BaseModel):
    """Request payload for PATCH /agent/campaigns/{campaign_id}."""

    model_config = ConfigDict(extra="forbid")

    owner_user_id: str = Field(..., min_length=1, max_length=64)
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    status: Literal["active", "paused", "archived"] | None = None


class SavedNoteCreateRequest(BaseModel):
    """Request payload for POST /agent/notes."""

    model_config = ConfigDict(extra="forbid")

    owner_user_id: str = Field(..., min_length=1, max_length=64)
    session_key: str
    campaign_id: str | None = None
    title: str = Field(..., min_length=1, max_length=120)
    content: str = Field(..., min_length=1, max_length=4000)
    tags: list[str] = Field(default_factory=list)


ComponentReasonType = Literal[
    "ok",
    "not_loaded",
    "unreachable",
    "collection_missing",
    "timeout",
    "error",
]


class ComponentHealth(BaseModel):
    """Per-component health state and generic reason code (never contains URIs or exception messages)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["healthy", "unhealthy"]
    reason: ComponentReasonType


class HealthComponentsMap(BaseModel):
    """Fixed four critical components reported by GET /health."""

    model_config = ConfigDict(extra="forbid")

    model: ComponentHealth
    storage: ComponentHealth
    database: ComponentHealth
    vector: ComponentHealth


class HealthResponse(BaseModel):
    """Response payload for GET /health."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "unavailable"]
    model_loaded: bool
    model_id: str
    quantization_active: str
    qdrant_connected: bool
    mongodb_connected: bool
    components: HealthComponentsMap


class LivenessResponse(BaseModel):
    """Response payload for GET /health/live."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["alive"] = "alive"


# ---------------------------------------------------------------------------
# Backoffice Admin Schemas (contracts/openapi.yaml)
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    """Request payload for POST /admin/auth/login."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)

    @field_validator("username", mode="before")
    @classmethod
    def _clean_username(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("username debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("username no puede estar vacío.")
        return cleaned


class AuthStatusResponse(BaseModel):
    """Response payload for /admin/auth/* endpoints."""

    model_config = ConfigDict(extra="forbid")

    authenticated: bool
    username: str | None = None
    expires_at: datetime | None = None


class DocumentSummary(BaseModel):
    """Summary metadata for a manual document."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str = Field(..., pattern=r"^[a-z0-9_]+$")
    filename: str
    file_type: Literal["md", "txt", "csv"]
    status: Literal["indexed", "error"]
    chunk_count: int = Field(..., ge=0)
    updated_at: datetime
    error_message: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)


class DocumentDetailResponse(DocumentSummary):
    """Document metadata plus full UTF-8 content for the Backoffice editor."""

    content: str


class DocumentUpdateRequest(BaseModel):
    """Request payload for PUT /admin/documents/{doc_id}."""

    model_config = ConfigDict(extra="forbid")

    content: str


class AdminSession(BaseModel):
    """Persistent Backoffice test chat session."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    title: str = Field(..., min_length=1, max_length=120)
    created_at: datetime
    updated_at: datetime


class CreateSessionRequest(BaseModel):
    """Request payload for POST /admin/sessions."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("title", mode="before")
    @classmethod
    def _clean_optional_title(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("title debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title no puede estar vacío.")
        return cleaned


class RenameSessionRequest(BaseModel):
    """Request payload for PATCH /admin/sessions/{session_id}."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=120)

    @field_validator("title", mode="before")
    @classmethod
    def _clean_title(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("title debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title no puede estar vacío.")
        return cleaned


class RetrievedChunkDebug(BaseModel):
    """Retrieved chunk debug info for Backoffice RAG inspector."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    fuente: str
    score: float
    text: str


class ChatDebugMetadata(BaseModel):
    """RAG, LangGraph, and agent_query latency/timeout telemetry attached to assistant messages."""

    model_config = ConfigDict(extra="forbid")

    intent: str
    decision: str
    llm_invoked: bool
    max_score: float | None = None
    sources: list[str] = Field(default_factory=list)
    retrieved_chunks: list[RetrievedChunkDebug] = Field(default_factory=list)
    latency_ms: float | None = None
    queue_wait_ms: float | None = None
    generation_ms: float | None = None
    retrieval_scores: list[float] = Field(default_factory=list)
    guardrail_triggered: bool = False
    generation_timeout_budget_ms: float | None = None
    queue_timeout_budget_ms: float | None = None
    generation_timeout_ratio: float | None = None
    queue_timeout_ratio: float | None = None
    timeout_risk: Literal["ok", "warning", "critical"] = "ok"
    failure_type: Literal["security", "content", "structural"] | None = None
    guardrail_layer: Literal["input", "tool_guard", "output_verifier", "runtime"] | None = None
    guardrail_reason: str | None = None


class AdminChatMessage(BaseModel):
    """Message stored in MongoDB 'messages' collection for a Backoffice chat session."""

    model_config = ConfigDict(extra="forbid")

    message_id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    debug: ChatDebugMetadata | None = None


class AdminChatRequest(BaseModel):
    """Request payload for POST /admin/sessions/{session_id}/chat."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=1, max_length=4000)

    @field_validator("query", mode="before")
    @classmethod
    def _clean_query(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("query debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query no puede estar vacía.")
        return cleaned


class AdminChatResponse(BaseModel):
    """Response payload for POST /admin/sessions/{session_id}/chat."""

    model_config = ConfigDict(extra="forbid")

    session: AdminSession
    user_message: AdminChatMessage
    assistant_message: AdminChatMessage


# ---------------------------------------------------------------------------
# Telemetry Schemas (feature 011 — contracts/telemetry-api.yaml & data-model.md)
# ---------------------------------------------------------------------------


TelemetryRecordType = Literal["log", "error"]
TelemetryOrigin = Literal[
    "log_interaction",
    "log_agent_api",
    "error_agent_api",
    "error_discord_bot",
    "error_backoffice",
]
ORIGIN_TO_RECORD_TYPE: dict[TelemetryOrigin, TelemetryRecordType] = {
    "log_interaction": "log",
    "log_agent_api": "log",
    "error_agent_api": "error",
    "error_discord_bot": "error",
    "error_backoffice": "error",
}
TelemetrySource = Literal["discord", "backoffice"]
TelemetryTimeoutRisk = Literal["ok", "warning", "critical"]
TelemetryFailureType = Literal["security", "content", "structural", "validation", "runtime"]
TelemetryGuardrailLayer = Literal["input", "tool_guard", "output_verifier", "runtime"]
TelemetryExportScope = Literal["filtered", "individual", "selection"]
TelemetryExportFormat = Literal["csv", "json", "md"]


class TelemetryEventIngestRequest(BaseModel):
    """Request payload for centralized telemetry ingestion (POST /telemetry/events and POST /admin/telemetry/events)."""

    model_config = ConfigDict(extra="forbid")

    origin: TelemetryOrigin
    source: TelemetrySource | None = None
    session_key: str | None = Field(default=None, max_length=200)
    user_id: str | None = Field(default=None, max_length=128)
    message: str = Field(..., min_length=1, max_length=8000)
    detail: str | None = Field(default=None, max_length=16000)
    error_code: str | None = Field(default=None, max_length=100)
    guardrail_layer: TelemetryGuardrailLayer | None = None
    failure_type: TelemetryFailureType | None = None
    latency_ms: float | None = Field(default=None, ge=0.0)

    @field_validator("message", mode="before")
    @classmethod
    def _clean_message(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("message debe ser una cadena.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message no puede estar vacío.")
        return cleaned


class TelemetryEventIngestResponse(BaseModel):
    """Response payload for 202 Accepted centralized telemetry ingestion."""

    model_config = ConfigDict(extra="forbid")

    accepted: bool = True
    record_type: TelemetryRecordType
    origin: TelemetryOrigin


class TelemetrySourceRef(BaseModel):
    """Summarized reference to a retrieved source document (without raw chunk text)."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str | None = Field(default=None, max_length=128)
    fuente: str = Field(..., min_length=1, max_length=300)
    score: float | None = None


class TelemetryRecord(BaseModel):
    """Full interaction/event telemetry document persisted in dmai_telemetry (telemetry_logs or telemetry_errors)."""

    model_config = ConfigDict(extra="forbid")

    interaction_id: str
    created_at: datetime
    record_type: TelemetryRecordType = "log"
    origin: TelemetryOrigin = "log_interaction"
    source: TelemetrySource | None = None
    session_key: str
    user_id_hash: str | None = Field(default=None, max_length=64)
    query: str
    query_truncated: bool = False
    response: str | None = None
    response_truncated: bool = False
    intent: str = "rules_query"
    decision: str = Field(..., min_length=1)
    llm_invoked: bool = False
    persistence_available: bool = True
    latency_ms: float | None = Field(default=None, ge=0.0)
    queue_wait_ms: float | None = Field(default=None, ge=0.0)
    generation_ms: float | None = Field(default=None, ge=0.0)
    timeout_risk: TelemetryTimeoutRisk = "ok"
    generation_timeout_budget_ms: float | None = Field(default=None, ge=0.0)
    queue_timeout_budget_ms: float | None = Field(default=None, ge=0.0)
    generation_timeout_ratio: float | None = Field(default=None, ge=0.0)
    queue_timeout_ratio: float | None = Field(default=None, ge=0.0)
    retrieved_count: int = Field(default=0, ge=0)
    max_score: float | None = None
    sources: list[TelemetrySourceRef] = Field(default_factory=list)
    executed_tools: list[str] = Field(default_factory=list)
    guardrail_triggered: bool = False
    failure_type: TelemetryFailureType | None = None
    guardrail_layer: TelemetryGuardrailLayer | None = None
    guardrail_reason: str | None = Field(default=None, max_length=300)
    error_code: str | None = Field(default=None, max_length=100)


class TelemetryListItem(BaseModel):
    """Compact row projection for the Backoffice Telemetry table."""

    model_config = ConfigDict(extra="forbid")

    interaction_id: str
    created_at: datetime
    record_type: TelemetryRecordType = "log"
    origin: TelemetryOrigin = "log_interaction"
    source: TelemetrySource | None = None
    session_key: str
    user_id_hash: str | None = None
    query_preview: str
    response_preview: str | None = None
    intent: str
    decision: str
    latency_ms: float | None = None
    timeout_risk: TelemetryTimeoutRisk = "ok"
    guardrail_triggered: bool = False
    retrieved_count: int = 0
    executed_tools: list[str] = Field(default_factory=list)
    query_truncated: bool = False
    response_truncated: bool = False


class TelemetryListResponse(BaseModel):
    """Paginated list response for GET /admin/telemetry."""

    model_config = ConfigDict(extra="forbid")

    items: list[TelemetryListItem]
    total: int
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1, le=100)
    total_pages: int = Field(..., ge=0)


class TelemetrySummary(BaseModel):
    """Aggregated KPI summary for GET /admin/telemetry/summary."""

    model_config = ConfigDict(extra="forbid")

    total_interactions: int
    log_count: int = 0
    error_count: int = 0
    avg_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    error_fallback_count: int
    error_fallback_rate: float
    guardrail_triggered_count: int
    timeout_risk_counts: dict[str, int]
    decision_counts: dict[str, int]
    origin_counts: dict[str, int] = Field(default_factory=dict)
    source_counts: dict[str, int]


class TelemetrySelectionExportRequest(BaseModel):
    """Request payload for POST /admin/telemetry/export (manual selection export)."""

    model_config = ConfigDict(extra="forbid")

    format: TelemetryExportFormat
    interaction_ids: list[str] = Field(..., min_length=1)

    @field_validator("interaction_ids", mode="before")
    @classmethod
    def _clean_and_dedupe_ids(cls, value: object) -> list[str]:
        if not isinstance(value, list):
            raise ValueError("interaction_ids debe ser una lista de identificadores.")
        seen: set[str] = set()
        cleaned: list[str] = []
        for raw in value:
            if not isinstance(raw, str):
                continue
            item = raw.strip()
            if item and item not in seen:
                seen.add(item)
                cleaned.append(item)
        if not cleaned:
            raise ValueError("interaction_ids debe contener al menos un identificador válido.")
        return cleaned


class TelemetryExportReport(BaseModel):
    """Structured JSON report returned by /admin/telemetry/export endpoints."""

    model_config = ConfigDict(extra="forbid")

    generated_at: datetime
    scope: TelemetryExportScope = "filtered"
    filters: dict[str, object] = Field(default_factory=dict)
    total_matching: int
    exported_count: int
    limit_applied: int
    truncated: bool
    summary: TelemetrySummary
    items: list[TelemetryRecord]
