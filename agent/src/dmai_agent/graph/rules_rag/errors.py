"""Internal error mapping for the rules/lore RAG subgraph (FR-020, no secrets exposed)."""

from __future__ import annotations

from typing import Literal

RulesRAGErrorCode = Literal[
    "qdrant_unavailable",
    "qdrant_timeout",
    "inference_unavailable",
    "inference_timeout",
    "invalid_structured_output",
    "inference_busy",
    "retrieval_error",
    "generation_error",
    "internal_error",
]


class RulesRAGUnavailableError(RuntimeError):
    """Internal fail-closed signal that maps to the deterministic FR-020 response."""

    def __init__(self, error_code: RulesRAGErrorCode, message: str = "") -> None:
        self.error_code: RulesRAGErrorCode = error_code
        super().__init__(message or error_code)


__all__ = ["RulesRAGErrorCode", "RulesRAGUnavailableError"]
