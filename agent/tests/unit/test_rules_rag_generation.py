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
        (r"Faltan $AC$ y $N$ para calcular $IPB = M + AC + N$.", "Faltan AC y N para calcular IPB = M + AC + N."),
        (r"Con $M$ alto requiere 2–3 acciones.", "Con M alto requiere 2–3 acciones."),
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


async def test_generate_draft_system_prompt_allows_illustrative_numeric_examples() -> None:
    captured: dict[str, object] = {}

    class _CapturingLLMClient:
        async def generate(self, system_prompt: str, user_prompt: str, **kwargs):  # type: ignore[no-untyped-def]
            captured["system_prompt"] = system_prompt
            captured["user_prompt"] = user_prompt
            return "Ejemplo: con CON 5, daño 10 y mitigación 3, 10 - 3 = 7; como 7 > 5, es Herida Leve."

    out = await generate_draft(
        _CapturingLLMClient(),
        "ponme un ejemplo de daño masivo",
        _make_evidence(),
    )
    assert "7 > 5" in out
    system_prompt = str(captured["system_prompt"]).lower()
    assert "ejemplo ilustrativo" in system_prompt
    assert "no rechaces ni pidas datos personales" in system_prompt
    assert "10 - 3 = 7" in system_prompt


async def test_generate_draft_uses_deterministic_temperature_by_default() -> None:
    captured_kwargs: dict[str, object] = {}

    class _CapturingLLMClient:
        async def generate(self, system_prompt: str, user_prompt: str, **kwargs):  # type: ignore[no-untyped-def]
            captured_kwargs.update(kwargs)
            return "Respuesta determinista."

    out = await generate_draft(_CapturingLLMClient(), "¿Regla?", _make_evidence())
    assert out == "Respuesta determinista."
    assert captured_kwargs.get("temperature") == 0.0
    options = captured_kwargs.get("options")
    assert isinstance(options, dict)
    assert "top_k" not in options
    assert "top_p" not in options
