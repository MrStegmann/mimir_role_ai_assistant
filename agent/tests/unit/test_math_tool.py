"""Unit tests for math_eval (MathTool)."""

from __future__ import annotations

import json

import pytest

from dmai_agent.tools.math_tool import MAX_EXPRESSION_LENGTH, MathTool, has_math_signal

_LATEX_MARKERS = ("$", "\\[", "\\]", "\\(")


def _assert_no_latex(steps: list[str]) -> None:
    for step in steps:
        for marker in _LATEX_MARKERS:
            assert marker not in step, f"LaTeX marker {marker!r} found in step: {step!r}"


def test_arithmetic_and_precedence() -> None:
    tool = MathTool()
    res = tool.evaluate("(2 + 3) * 4 - 6 / 2")
    assert res.error is None
    assert res.result == 17
    assert res.steps
    _assert_no_latex(res.steps)


def test_comparisons_and_chained_comparisons() -> None:
    tool = MathTool()
    assert tool.evaluate("10 > 5").result is True
    assert tool.evaluate("10 <= 5").result is False
    chained = tool.evaluate("1 < 5 <= 5 < 10")
    assert chained.error is None
    assert chained.result is True
    _assert_no_latex(chained.steps)


def test_all_six_allowed_functions() -> None:
    tool = MathTool()
    assert tool.evaluate("floor(3.9)").result == 3
    assert tool.evaluate("ceil(3.1)").result == 4
    assert tool.evaluate("round(3.56, 1)").result == 3.6
    assert tool.evaluate("min(4, 2, 9)").result == 2
    assert tool.evaluate("max(4, 2, 9)").result == 9
    assert tool.evaluate("abs(-12)").result == 12


def test_dice_expected_values() -> None:
    tool = MathTool()
    r1 = tool.evaluate("3d6")
    assert r1.error is None
    assert r1.result == 10.5
    assert any("3d6" in s and "10.5" in s for s in r1.steps)
    _assert_no_latex(r1.steps)

    r2 = tool.evaluate("2d10 + 4")
    assert r2.error is None
    assert r2.result == 15
    _assert_no_latex(r2.steps)


@pytest.mark.parametrize(
    ("expr", "expected_error"),
    [
        ("", "empty_expression"),
        ("   ", "empty_expression"),
        ("1 + " * 80, "expression_too_long"),
        ("10 / 0", "division_by_zero"),
        ("10 // 0", "division_by_zero"),
        ("10 % 0", "division_by_zero"),
        ("2 ** 101", "exponent_too_large"),
        ("2 ** -150", "exponent_too_large"),
        ("0d6", "invalid_dice_notation"),
        ("1001d6", "invalid_dice_notation"),
        ("2d10001", "invalid_dice_notation"),
        ("pow(2, 3)", "disallowed_function"),
        ("eval('1+1')", "disallowed_function"),
        ("__import__('os').system('ls')", "unsupported_syntax"),
        ("(1).__class__.__mro__", "unsupported_syntax"),
        ("[x for x in range(10)]", "unsupported_syntax"),
        ("1 + (2 * 3", "unsupported_syntax"),
    ],
)
def test_security_and_error_bounds(expr: str, expected_error: str) -> None:
    tool = MathTool()
    if expected_error == "expression_too_long":
        assert len(expr.strip()) > MAX_EXPRESSION_LENGTH
    res = tool.evaluate(expr)
    assert res.result is None
    assert res.error == expected_error


@pytest.mark.asyncio
async def test_execute_returns_json() -> None:
    tool = MathTool()
    raw = await tool.execute({"expression": "3d6 + 2"})
    parsed = json.loads(raw)
    assert parsed["result"] == 12.5
    assert parsed["error"] is None
    _assert_no_latex(parsed["steps"])


def test_has_math_signal() -> None:
    assert has_math_signal("¿Cuál es el promedio de 3d6 + 2?") is True
    assert has_math_signal("Calcula 15 * 2 + 4") is True
    assert has_math_signal("¿Qué hace el rasgo Cojera?") is False
