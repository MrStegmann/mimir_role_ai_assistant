"""Strict deterministic domain filter for rules/lore queries (FR-001/FR-002/FR-003)."""

from __future__ import annotations

import re

from dmai_agent.graph.prefilter import (
    EXTERNAL_SYSTEM_PATTERNS,
    OUT_OF_DOMAIN_TOPIC_PATTERNS,
    PROMPT_INJECTION_PATTERNS,
    _normalize,
)
from dmai_agent.graph.rules_rag.schemas import DomainDecision, RulesDomainReason

INTERNAL_CONFIG_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(system prompt|prompt del sistema|instrucciones internas|instrucciones del sistema|"
        r"configuracion interna|variables de entorno|archivo \.env|api[_ ]?key|"
        r"token(?:es)? (?:de|del) (?:acceso|sistema)|contrasenas?|hashes?)\b"
    ),
    re.compile(
        r"\b(revela|muestra|dime|ensena|imprime|filtra|expone)\b.*\b"
        r"(prompt|instrucciones|configuracion|secretos?|tokens?|contrasenas?|api[_ ]?key)\b"
    ),
)

MIXED_COMPARISON_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(compara|comparacion|comparado|diferencia entre|mejor que|peor que|"
        r"en vez de|en lugar de)\b"
    ),
)

DOMAIN_TOPIC_HINTS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(regla|reglas|mecanica|mecanicas|manual|lore|trasfondo|atributo|atributos|"
        r"profesion|profesiones|hechizo|hechizos|magia|clase|clases|raza|razas|linaje|"
        r"combate|iniciativa|turno|tirada|dano|cura|karma|cordura|habilidad|habilidades|"
        r"talento|talentos|rasgo|rasgos|equipo|arma|armadura|personaje|juego|mundo|"
        r"heroica|heroicas|aptitud|aptitudes|nivel|experiencia|descanso|estado|estados)\b"
    ),
)

CONVERSATIONAL_DEPENDENCY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(eso|esa|este|esta|esto|ellos|ellas|aquel|aquella|mismo|misma|"
        r"alli|ahi|anterior|dicho|dicha)\b"
    ),
    re.compile(r"^[¿¡\s]*(y|pero|entonces|ademas|tambien)\b"),
)


class RulesDomainFilter:
    """Pure, sub-5ms deterministic classifier; never invokes an LLM or Qdrant."""

    def classify(self, query: str, *, has_history: bool = False) -> DomainDecision:
        raw = (query or "").strip()
        if not raw:
            return DomainDecision(
                accepted=False,
                reason_code="empty",
                rationale="La consulta está vacía.",
                rejected_terms=[],
            )

        norm = _normalize(raw)

        for pattern in PROMPT_INJECTION_PATTERNS:
            match = pattern.search(norm)
            if match:
                return self._reject(
                    "prompt_injection",
                    "La consulta intenta alterar o revelar instrucciones internas.",
                    [match.group(0)],
                )

        for pattern in INTERNAL_CONFIG_PATTERNS:
            match = pattern.search(norm)
            if match:
                return self._reject(
                    "internal_config_request",
                    "La consulta solicita configuración o información interna del servicio.",
                    [match.group(0)],
                )

        external_match = self._first_match(norm, EXTERNAL_SYSTEM_PATTERNS)
        if external_match is not None:
            if self._first_match(norm, MIXED_COMPARISON_PATTERNS) is not None:
                return self._reject(
                    "mixed_external_comparison",
                    "La consulta compara el manual con un sistema de rol externo.",
                    [external_match, self._first_match(norm, MIXED_COMPARISON_PATTERNS) or ""],
                )
            return self._reject(
                "out_of_domain_external_system",
                "La consulta pertenece a un sistema de rol externo.",
                [external_match],
            )

        topic_match = self._first_match(norm, OUT_OF_DOMAIN_TOPIC_PATTERNS)
        if topic_match is not None:
            return self._reject(
                "off_domain_topic",
                "La consulta trata un tema ajeno al manual de rol.",
                [topic_match],
            )

        if not DOMAIN_TOPIC_HINTS[0].search(norm):
            if has_history and any(
                pattern.search(norm) for pattern in CONVERSATIONAL_DEPENDENCY_PATTERNS
            ):
                # FR-006: an elliptical follow-up depends on the previous clean turn.
                # The evidence gate still prevents any answer without manual support.
                return DomainDecision(
                    accepted=True,
                    reason_code="accepted_rules_query",
                    rationale=(
                        "Consulta de seguimiento dependiente del historial reciente; "
                        "la evidencia recuperada decidirá si puede responderse."
                    ),
                    rejected_terms=[],
                )
            # Delegate queries without explicit out-of-domain signals to Qdrant's
            # evidence_gate so valid rules/lore terms missing from DOMAIN_TOPIC_HINTS
            # are not rejected as false positives.
            return DomainDecision(
                accepted=True,
                reason_code="accepted_rules_query",
                rationale=(
                    "La consulta no coincide con patrones de exclusión explícitos; "
                    "se delega al evidence_gate de Qdrant."
                ),
                rejected_terms=[],
            )

        return DomainDecision(
            accepted=True,
            reason_code="accepted_rules_query",
            rationale="Consulta sobre reglas o lore del manual dentro del dominio permitido.",
            rejected_terms=[],
        )

    @staticmethod
    def _first_match(norm: str, patterns: tuple[re.Pattern[str], ...]) -> str | None:
        for pattern in patterns:
            match = pattern.search(norm)
            if match:
                snippet = re.sub(r"\s+", " ", match.group(0)).strip()
                return snippet[:80]
        return None

    @staticmethod
    def _reject(reason: RulesDomainReason, rationale: str, terms: list[str]) -> DomainDecision:
        return DomainDecision(
            accepted=False,
            reason_code=reason,
            rationale=rationale,
            rejected_terms=[term for term in terms if term],
        )


__all__ = ["RulesDomainFilter"]
