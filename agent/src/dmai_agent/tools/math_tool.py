"""Safe AST-based math and dice expected-value evaluator (FR-008..FR-010)."""

from __future__ import annotations

import ast
import json
import math
import operator
import re
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from dmai_agent.persistence.csv_catalog_store import _DICE_RE

MAX_EXPRESSION_LENGTH = 200
MAX_EXPONENT_ABS = 100
MAX_DICE_COUNT = 1000
MAX_DICE_SIDES = 10000

_ALLOWED_BIN_OPS: dict[type[ast.operator], tuple[str, Callable[[Any, Any], Any]]] = {
    ast.Add: ("+", operator.add),
    ast.Sub: ("-", operator.sub),
    ast.Mult: ("*", operator.mul),
    ast.Div: ("/", operator.truediv),
    ast.FloorDiv: ("//", operator.floordiv),
    ast.Mod: ("%", operator.mod),
    ast.Pow: ("**", operator.pow),
}

_ALLOWED_UNARY_OPS: dict[type[ast.unaryop], tuple[str, Callable[[Any], Any]]] = {
    ast.UAdd: ("+", operator.pos),
    ast.USub: ("-", operator.neg),
}

_ALLOWED_CMP_OPS: dict[type[ast.cmpop], tuple[str, Callable[[Any, Any], bool]]] = {
    ast.Eq: ("==", operator.eq),
    ast.NotEq: ("!=", operator.ne),
    ast.Lt: ("<", operator.lt),
    ast.LtE: ("<=", operator.le),
    ast.Gt: (">", operator.gt),
    ast.GtE: (">=", operator.ge),
}

_ALLOWED_FUNCTIONS: dict[str, Callable[..., Any]] = {
    "floor": math.floor,
    "ceil": math.ceil,
    "round": round,
    "min": min,
    "max": max,
    "abs": abs,
}

_MATH_SIGNAL_RE = re.compile(
    r"(?:\b\d+\s*[dD]\s*\d+\b|"
    r"\b(?:calcul\w*|promedio|media|valor\s+esperado|f[oó]rmula|suma|resta|"
    r"multiplic\w*|divid\w*|porcentaje|compar\w*|mayor\s+que|menor\s+que|da[ñn]o\s+medio)\b|"
    r"\d\s*[\+\-\*/\^=<>]\s*\d)",
    re.IGNORECASE,
)


def has_math_signal(query: str) -> bool:
    """Return True when a player query likely involves arithmetic, formulas, or dice averages."""
    return bool(query and _MATH_SIGNAL_RE.search(query))


def _format_number(value: int | float | bool) -> str:
    if isinstance(value, bool):
        return "verdadero" if value else "falso"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.6g}"
    return str(value)


class _ControlledMathError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class MathEvalRequest(BaseModel):
    """Strict input schema for math_eval."""

    model_config = ConfigDict(extra="forbid")

    expression: str = Field(..., description="Expresión numérica o con notación de dados.")

    @field_validator("expression", mode="before")
    @classmethod
    def _validate_expression(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("empty_expression")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("empty_expression")
        if len(cleaned) > MAX_EXPRESSION_LENGTH:
            raise ValueError("expression_too_long")
        return cleaned


class MathEvalResult(BaseModel):
    """Structured output schema for math_eval (zero LaTeX delimiters)."""

    model_config = ConfigDict(extra="forbid")

    expression: str
    result: int | float | bool | None = None
    steps: list[str] = Field(default_factory=list)
    error: str | None = None


def _replace_dice_notation(expression: str, steps: list[str]) -> str:
    """Replace NdS dice notation with exact expected value N * (S + 1) / 2."""

    def _sub(match: re.Match[str]) -> str:
        count = int(match.group(1))
        sides = int(match.group(2))
        if count < 1 or count > MAX_DICE_COUNT or sides < 1 or sides > MAX_DICE_SIDES:
            raise _ControlledMathError("invalid_dice_notation")
        expected = count * (sides + 1) / 2
        formatted = _format_number(expected)
        steps.append(
            f"{count}d{sides} (promedio) = {count} * ({sides} + 1) / 2 = {formatted}"
        )
        return f"({expected})"

    # Guard against identifier tokens like "x3d6y"
    pattern = re.compile(r"(?<![A-Za-z0-9_])" + _DICE_RE.pattern + r"(?![A-Za-z0-9_])")
    return pattern.sub(_sub, expression)


def _eval_ast_node(node: ast.AST, steps: list[str]) -> int | float | bool:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, steps)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise _ControlledMathError("unsupported_syntax")
        if isinstance(node.value, float) and not math.isfinite(node.value):
            raise _ControlledMathError("unsupported_syntax")
        return node.value

    if isinstance(node, ast.UnaryOp):
        op_entry = _ALLOWED_UNARY_OPS.get(type(node.op))
        if op_entry is None:
            raise _ControlledMathError("unsupported_syntax")
        _, func = op_entry
        operand = _eval_ast_node(node.operand, steps)
        if isinstance(operand, bool):
            raise _ControlledMathError("unsupported_syntax")
        return func(operand)

    if isinstance(node, ast.BinOp):
        op_entry = _ALLOWED_BIN_OPS.get(type(node.op))
        if op_entry is None:
            raise _ControlledMathError("unsupported_syntax")
        symbol, func = op_entry
        left = _eval_ast_node(node.left, steps)
        right = _eval_ast_node(node.right, steps)
        if isinstance(left, bool) or isinstance(right, bool):
            raise _ControlledMathError("unsupported_syntax")
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT_ABS:
            raise _ControlledMathError("exponent_too_large")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise _ControlledMathError("division_by_zero")
        try:
            val = func(left, right)
        except ZeroDivisionError as exc:
            raise _ControlledMathError("division_by_zero") from exc
        except OverflowError as exc:
            raise _ControlledMathError("exponent_too_large") from exc
        if isinstance(val, float) and not math.isfinite(val):
            raise _ControlledMathError("unsupported_syntax")
        steps.append(f"{_format_number(left)} {symbol} {_format_number(right)} = {_format_number(val)}")
        return val

    if isinstance(node, ast.Compare):
        left = _eval_ast_node(node.left, steps)
        if isinstance(left, bool):
            raise _ControlledMathError("unsupported_syntax")
        overall = True
        current_left = left
        parts = [_format_number(left)]
        for op, comparator in zip(node.ops, node.comparators):
            op_entry = _ALLOWED_CMP_OPS.get(type(op))
            if op_entry is None:
                raise _ControlledMathError("unsupported_syntax")
            symbol, func = op_entry
            right = _eval_ast_node(comparator, steps)
            if isinstance(right, bool):
                raise _ControlledMathError("unsupported_syntax")
            parts.append(symbol)
            parts.append(_format_number(right))
            if not func(current_left, right):
                overall = False
            current_left = right
        steps.append(f"{' '.join(parts)} -> {'verdadero' if overall else 'falso'}")
        return overall

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise _ControlledMathError("unsupported_syntax")
        func_name = node.func.id
        func = _ALLOWED_FUNCTIONS.get(func_name)
        if func is None:
            raise _ControlledMathError("disallowed_function")
        args: list[int | float] = []
        for arg in node.args:
            val = _eval_ast_node(arg, steps)
            if isinstance(val, bool):
                raise _ControlledMathError("unsupported_syntax")
            args.append(val)
        if not args:
            raise _ControlledMathError("unsupported_syntax")
        try:
            res = func(*args)
        except (TypeError, ValueError) as exc:
            raise _ControlledMathError("unsupported_syntax") from exc
        if isinstance(res, float) and not math.isfinite(res):
            raise _ControlledMathError("unsupported_syntax")
        formatted_args = ", ".join(_format_number(a) for a in args)
        steps.append(f"{func_name}({formatted_args}) = {_format_number(res)}")
        return res

    raise _ControlledMathError("unsupported_syntax")


def _normalize_result(value: int | float | bool) -> int | float | bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, float) and value.is_integer() and abs(value) <= 10**15:
        return int(value)
    if isinstance(value, float):
        return round(value, 10)
    return value


class MathTool:
    """Deterministic safe AST evaluator for arithmetic, comparisons, and dice averages."""

    @staticmethod
    def get_tool_definitions() -> list[dict[str, Any]]:
        """Return OpenAI/Ollama-compatible tool schema for math_eval."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "math_eval",
                    "description": (
                        "Evalúa de forma exacta y segura expresiones aritméticas, comparaciones "
                        "numéricas, funciones permitidas (floor, ceil, round, min, max, abs) y "
                        "valor esperado de notaciones de dados (ej. 3d6 -> 10.5)."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "expression": {
                                "type": "string",
                                "description": (
                                    "Expresión numérica o con notación de dados "
                                    "(máx. 200 caracteres)."
                                ),
                            }
                        },
                        "required": ["expression"],
                    },
                },
            }
        ]

    def evaluate(self, expression: str) -> MathEvalResult:
        """Evaluate an expression deterministically and return plain-text steps."""
        raw_expr = expression if isinstance(expression, str) else ""
        try:
            req = MathEvalRequest(expression=raw_expr)
        except ValidationError as exc:
            err_msg = str(exc)
            code = (
                "expression_too_long"
                if "expression_too_long" in err_msg
                else "empty_expression"
            )
            return MathEvalResult(expression=raw_expr, result=None, steps=[], error=code)

        steps: list[str] = []
        try:
            prepared = _replace_dice_notation(req.expression, steps)
            tree = ast.parse(prepared, mode="eval")
            raw_result = _eval_ast_node(tree, steps)
        except _ControlledMathError as exc:
            return MathEvalResult(
                expression=req.expression,
                result=None,
                steps=[],
                error=exc.code,
            )
        except SyntaxError:
            return MathEvalResult(
                expression=req.expression,
                result=None,
                steps=[],
                error="unsupported_syntax",
            )

        result = _normalize_result(raw_result)
        if not steps:
            steps.append(f"{req.expression} = {_format_number(result)}")
        return MathEvalResult(
            expression=req.expression,
            result=result,
            steps=steps,
            error=None,
        )

    async def execute(self, arguments: Any = None) -> str:
        """Execute math_eval from LLM tool arguments and return JSON string."""
        if not isinstance(arguments, dict):
            return json.dumps(
                MathEvalResult(
                    expression="",
                    result=None,
                    steps=[],
                    error="empty_expression",
                ).model_dump(mode="json"),
                ensure_ascii=False,
            )
        expr = arguments.get("expression", "")
        res = self.evaluate(expr if isinstance(expr, str) else "")
        return json.dumps(res.model_dump(mode="json"), ensure_ascii=False)


__all__ = [
    "MAX_DICE_COUNT",
    "MAX_DICE_SIDES",
    "MAX_EXPONENT_ABS",
    "MAX_EXPRESSION_LENGTH",
    "MathEvalRequest",
    "MathEvalResult",
    "MathTool",
    "has_math_signal",
]
