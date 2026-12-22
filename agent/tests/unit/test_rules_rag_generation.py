"""Unit tests for rules_rag generation helpers (LaTeX sanitizer and truncation)."""

from __future__ import annotations

import pytest

from dmai_agent.graph.rules_rag.generation import (
    _strip_latex_math,
    generate_draft,
    regenerate_once,
)
from dmai_agent.graph.rules_rag.schemas import UnsupportedClaim
from dmai_agent.rag.schemas import ChunkPayload, SearchResult


def _make_evidence() -> list[SearchResult]:
    return [
        SearchResult(
            chunk_id="c1",
            text="Regla de prueba con daño 3d6 durante 1 turno.",
            score=0.9,
            payload=ChunkPayload(
                doc_id="guia_runas",
                tipo="regla",
                categoria="reglas_sistema",
                nivel_rango="general",
                fuente="guia_runas.md :: Principios Fundamentales",
            ),
        )
    ]


class _StaticLLMClient:
    def __init__(self, response: str) -> None:
        self.response = response

    async def generate(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.response


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (r"Inflige $3\text{d}6$ de daño.", "Inflige 3d6 de daño."),
        (r"Dura $1\text{ turno}$ completo.", "Dura 1 turno completo."),
        (r"Cuesta $2$ o $4$ puntos de maná.", "Cuesta 2 o 4 puntos de maná."),
        (r"Requiere $M \ge 4$ y $2 \times 3$.", "Requiere M ≥ 4 y 2 × 3."),
        (r"Valores: $M = 0, N = -2$.", "Valores: M = 0, N = -2."),
        (r"Ajuste $M = 4, AC = 1, N = -2$ aplicado.", "Ajuste M = 4, AC = 1, N = -2 aplicado."),
        (r"Fórmula: $$\text{IPB} = M + AC + N$$", "Fórmula: IPB = M + AC + N"),
        (r"Solo \text{texto plano} sin dólares.", "Solo texto plano sin dólares."),
        ("Cuesta $100 y luego $50 en monedas.", "Cuesta $100 y luego $50 en monedas."),
        ("Cuesta $10 y luego $20.", "Cuesta $10 y luego $20."),
        ("Texto normal sin sintaxis especial.", "Texto normal sin sintaxis especial."),
    ],
)
def test_strip_latex_math_cases(raw: str, expected: str) -> None:
    assert _strip_latex_math(raw) == expected


async def test_generate_draft_sanitizes_latex() -> None:
    client = _StaticLLMClient(r"Inflige $3\text{d}6$ durante $1\text{ turno}$.")
    out = await generate_draft(client, "¿Cuánto daño hace?", _make_evidence())
    assert out == "Inflige 3d6 durante 1 turno."


async def test_regenerate_once_sanitizes_latex() -> None:
    client = _StaticLLMClient(r"Coste de $2$ maná y $M \ge 4$.")
    out = await regenerate_once(
        client,
        "¿Cuánto cuesta?",
        _make_evidence(),
        [UnsupportedClaim(claim="inventado", reason="no consta")],
    )
    assert out == "Coste de 2 maná y M ≥ 4."
