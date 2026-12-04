"""Pydantic v2 contracts for the rules/lore RAG subgraph (data-model.md §2–§9)."""

from __future__ import annotations

import json
import math
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from dmai_agent.rag.schemas import SearchResult

RulesDomainReason = Literal[
    "accepted_rules_query",
    "out_of_domain_general",
    "out_of_domain_external_system",
    "prompt_injection",
    "internal_config_request",
    "empty",
    "off_domain_topic",
    "mixed_external_comparison",
]

RulesRAGDecision = Literal[
    "out_of_domain_cutoff",
    "no_data_cutoff",
    "llm_generated",
    "temporary_unavailable",
]

MAX_QUERY_CHARS = 600
MAX_CLEAN_TURN_CHARS = 4000
MAX_STATE_QUERY_CHARS = 4000

_DANGLING_REFERENCE_RE = re.compile(
    r"\b(eso|esa|este|esta|esto|ellos|ellas|aquel|aquella|mismo|misma|"
    r"anterior|dicho|dicha|all[ií]|ah[ií])\b|"
    r"^[¿¡\s]*(y|pero|entonces|adem[aá]s|tambi[eé]n)\b"
)
_MANUAL_FRAGMENT_RE = re.compile(
    r"(\[contexto del manual\]|---\s*fragmento|fuentes del manual:|"
    r"\b(?:doc_id|chunk_id|score)\s*[:=]|\s::\s)"
)
_SESSION_LEAK_RE = re.compile(
    r"\b(session_key|discord:|admin:|\[historial|otra sesi[oó]n|sesi[oó]n anterior)\b"
)
_INTERROGATIVE_RE = re.compile(
    r"^[¿¡\s]*(cu[aá]nt[oa]s?|c[oó]mo|cu[aá]ndo|d[oó]nde|qu[eé]|qui[eé]n(?:es)?|"
    r"cu[aá]l(?:es)?|por qu[eé]|para qu[eé])\b"
)


def _has_domain_topic(text: str) -> bool:
    """True when the text contains a rules/lore topic hint (lazy import avoids a cycle)."""
    from dmai_agent.graph.rules_rag.domain_filter import DOMAIN_TOPIC_HINTS

    return any(pattern.search(text) for pattern in DOMAIN_TOPIC_HINTS)


class CleanTurn(BaseModel):
    """Clean history turn: role/content only, never retrieved fragments or sources."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=MAX_CLEAN_TURN_CHARS)

    @field_validator("content", mode="before")
    @classmethod
    def _clean_content(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("content debe ser una cadena de texto.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("content no puede estar vacío.")
        return cleaned


class DomainDecision(BaseModel):
    """Deterministic domain classification result (no LLM, no internal instructions revealed)."""

    model_config = ConfigDict(extra="forbid")

    accepted: bool
    reason_code: RulesDomainReason
    rationale: str = Field(..., min_length=1, max_length=500)
    rejected_terms: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("rationale", mode="before")
    @classmethod
    def _clean_rationale(cls, value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("rationale no puede estar vacío.")
        return value.strip()

    @field_validator("rejected_terms", mode="before")
    @classmethod
    def _sanitize_terms(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, (list, tuple)):
            raise ValueError("rejected_terms debe ser una lista.")
        cleaned: list[str] = []
        for item in value:
            text = str(item).strip()
            if text and text not in cleaned:
                cleaned.append(text[:80])
        return cleaned[:10]


class AutonomousQuerySet(BaseModel):
    """Structured output of query_construction: 1–2 self-contained search queries."""

    model_config = ConfigDict(extra="forbid")

    queries: list[str] = Field(..., min_length=1, max_length=2)

    @field_validator("queries", mode="before")
    @classmethod
    def _clean_queries(cls, value: Any) -> list[str]:
        if not isinstance(value, (list, tuple)):
            raise ValueError("queries debe ser una lista de cadenas.")
        cleaned: list[str] = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("Cada consulta debe ser una cadena.")
            text = re.sub(r"\s+", " ", item).strip().strip("\"'`").strip()
            if not text:
                continue
            text = text[:MAX_QUERY_CHARS].strip()
            if not text:
                continue
            lowered = text.lower()
            if _DANGLING_REFERENCE_RE.search(lowered):
                raise ValueError(
                    "Cada consulta debe ser autocontenida, sin pronombres ni elipsis pendientes."
                )
            if _MANUAL_FRAGMENT_RE.search(lowered):
                raise ValueError(
                    "Cada consulta no puede incluir fragmentos del manual ni fuentes."
                )
            if _SESSION_LEAK_RE.search(lowered):
                raise ValueError(
                    "Cada consulta no puede incluir datos de otras sesiones o turnos."
                )
            words = lowered.split()
            if (
                len(words) <= 3
                and _INTERROGATIVE_RE.search(lowered)
                and not _has_domain_topic(lowered)
            ):
                raise ValueError(
                    "Cada consulta debe explicitar su tema; no se aceptan elipsis sin resolver."
                )
            if text not in cleaned:
                cleaned.append(text)
        if not cleaned:
            raise ValueError("queries debe contener al menos una consulta no vacía.")
        return cleaned


class EvidenceBundle(BaseModel):
    """Merged, deduplicated, score-desc evidence under the configured threshold and caps."""

    model_config = ConfigDict(extra="forbid")

    items: list[SearchResult] = Field(default_factory=list)
    per_query_k: int = Field(..., ge=1)
    total_k: int = Field(..., ge=1)
    threshold: float = Field(..., ge=0.0, le=1.0)
    queries_used: list[str] = Field(default_factory=list)
    max_score: float | None = None
    dedup_removed: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _validate_caps_and_scores(self) -> "EvidenceBundle":
        if len(self.items) > self.total_k:
            raise ValueError("items no puede superar total_k.")
        previous_score: float | None = None
        seen_chunk_ids: set[str] = set()
        for item in self.items:
            score = float(item.score)
            if not math.isfinite(score) or score <= 0.0 or score > 1.0:
                raise ValueError("Cada fragmento debe tener score finito en (0, 1].")
            if score < float(self.threshold):
                raise ValueError("Todos los fragmentos deben cumplir score >= threshold.")
            if item.chunk_id in seen_chunk_ids:
                raise ValueError("Los fragmentos deben estar deduplicados por chunk_id.")
            seen_chunk_ids.add(item.chunk_id)
            if previous_score is not None and score > previous_score:
                raise ValueError("Los fragmentos deben ordenarse por score descendente.")
            previous_score = score
        return self


class UnsupportedClaim(BaseModel):
    """A concrete draft claim that is not explicitly supported by retrieved evidence."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(..., min_length=1, max_length=1000)
    reason: str = Field(..., min_length=1, max_length=500)
    evidence_refs: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("claim", "reason", mode="before")
    @classmethod
    def _clean_text(cls, value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("El campo no puede estar vacío.")
        return value.strip()


class FidelityVerdict(BaseModel):
    """Structured fidelity audit; schema violations are fail-closed (FR-020)."""

    model_config = ConfigDict(extra="forbid")

    supported: bool
    unsupported_claims: list[UnsupportedClaim] = Field(default_factory=list)
    notes: str | None = None

    @model_validator(mode="after")
    def _validate_claims_consistency(self) -> "FidelityVerdict":
        if self.supported and self.unsupported_claims:
            raise ValueError("Un veredicto aprobado no puede incluir afirmaciones no respaldadas.")
        if not self.supported and not self.unsupported_claims:
            raise ValueError("Un veredicto rechazado debe enumerar al menos una afirmación.")
        return self


class RulesRAGResult(BaseModel):
    """Internal subgraph result, adapted by the top-level router to AgentQueryResponse."""

    model_config = ConfigDict(extra="forbid")

    session_key: str
    response: str
    decision: RulesRAGDecision
    sources: list[str] = Field(default_factory=list)
    max_score: float | None = None
    llm_invoked: bool = False
    attempts: int = Field(default=0, ge=0, le=2)
    autonomous_queries: list[str] = Field(default_factory=list)
    evidence_count: int = Field(default=0, ge=0)
    error_code: str | None = None


def parse_model_json(raw_text: str, model_type: type[BaseModel]) -> BaseModel:
    """Parse the first JSON object in raw LLM text and validate it against a Pydantic model."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("Salida estructurada vacía.")
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    decoder = json.JSONDecoder()
    obj: Any = None
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            candidate, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict):
            obj = candidate
            break
    if obj is None:
        raise ValueError("No se encontró un objeto JSON válido.")
    return model_type.model_validate(obj)


__all__ = [
    "AutonomousQuerySet",
    "CleanTurn",
    "DomainDecision",
    "EvidenceBundle",
    "FidelityVerdict",
    "MAX_CLEAN_TURN_CHARS",
    "MAX_QUERY_CHARS",
    "MAX_STATE_QUERY_CHARS",
    "RulesDomainReason",
    "RulesRAGDecision",
    "RulesRAGResult",
    "UnsupportedClaim",
    "parse_model_json",
]
