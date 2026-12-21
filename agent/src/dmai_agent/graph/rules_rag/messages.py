"""Fixed Spanish messages for the rules/lore RAG subgraph (FR-003/FR-010/FR-017/FR-020)."""

from __future__ import annotations

OUT_OF_DOMAIN_MESSAGE = (
    "Solo puedo responder consultas sobre las reglas y el lore de "
    "**El Gran Libro de las Cosas**."
)

INSUFFICIENT_EVIDENCE_MESSAGE = (
    "No he encontrado información suficiente y verificada en "
    "**El Gran Libro de las Cosas** para responder con seguridad a esa consulta."
)

TEMPORARY_UNAVAILABLE_MESSAGE = (
    "El servicio no está disponible temporalmente. Por favor, inténtalo de nuevo más tarde."
)

UNREGISTERED_MAGIC_TYPE_MESSAGE = "Ese tipo de magia no está registrada."

__all__ = [
    "INSUFFICIENT_EVIDENCE_MESSAGE",
    "OUT_OF_DOMAIN_MESSAGE",
    "TEMPORARY_UNAVAILABLE_MESSAGE",
    "UNREGISTERED_MAGIC_TYPE_MESSAGE",
]
