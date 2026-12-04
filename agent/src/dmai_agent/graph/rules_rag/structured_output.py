"""Tolerant structured-output extraction for the rules/lore RAG subgraph (FR-008/FR-014)."""

from __future__ import annotations

from pydantic import BaseModel

from dmai_agent.graph.rules_rag.schemas import parse_model_json


class StructuredOutputError(ValueError):
    """Raised when an LLM control step does not return a valid structured object."""


def extract_structured_output(raw_text: str, model_type: type[BaseModel]) -> BaseModel:
    """Extract and validate the first JSON object in raw LLM text (tolerant of code fences)."""
    try:
        return parse_model_json(raw_text, model_type)
    except Exception as exc:  # noqa: BLE001 - normalized internal error
        raise StructuredOutputError(str(exc)) from exc


__all__ = ["StructuredOutputError", "extract_structured_output"]
