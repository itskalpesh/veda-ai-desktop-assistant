"""Safe calculator and descriptive statistics helpers for VEDA."""

from __future__ import annotations

import ast
import math
import statistics
from typing import Any


_FUNCTIONS = {
    "abs": abs, "round": round, "sqrt": math.sqrt, "ceil": math.ceil,
    "floor": math.floor, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log, "log10": math.log10, "exp": math.exp,
    "mean": statistics.mean, "median": statistics.median,
    "stdev": statistics.stdev, "variance": statistics.variance,
    "sum": sum, "min": min, "max": max,
}
_BINARY = {ast.Add: lambda a,b:a+b, ast.Sub: lambda a,b:a-b, ast.Mult: lambda a,b:a*b,
           ast.Div: lambda a,b:a/b, ast.FloorDiv: lambda a,b:a//b, ast.Mod: lambda a,b:a%b,
           ast.Pow: lambda a,b:a**b}
_UNARY = {ast.UAdd: lambda x:x, ast.USub: lambda x:-x}


def calculate(expression: str) -> dict[str, Any]:
    if len(expression) > 500:
        raise ValueError("Expression is too long.")
    try:
        tree = ast.parse(expression, mode="eval")
        value = _evaluate(tree.body)
    except (SyntaxError, ZeroDivisionError, OverflowError, ValueError, TypeError) as exc:
        raise ValueError(f"Could not safely calculate that expression: {exc}") from exc
    if isinstance(value, complex) or not math.isfinite(float(value)):
        raise ValueError("The result must be a finite real number.")
    return {"expression": expression, "result": value}


def _evaluate(node: ast.AST) -> Any:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent is too large.")
        if isinstance(node.op, ast.Pow) and abs(left) > 1e100:
            raise ValueError("Base is too large.")
        result = _BINARY[type(node.op)](left, right)
        if isinstance(result, int) and result.bit_length() > 4096:
            raise ValueError("Result is too large.")
        return result
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_evaluate(node.operand))
    if isinstance(node, ast.Name) and node.id == "pi":
        return math.pi
    if isinstance(node, ast.Name) and node.id == "e":
        return math.e
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS and not node.keywords:
        args = [_evaluate(arg) for arg in node.args]
        return _FUNCTIONS[node.func.id](*args)
    raise ValueError("Only arithmetic and approved math/statistics functions are allowed.")


def analyze(values: list[float]) -> dict[str, Any]:
    if not values or len(values) > 100_000:
        raise ValueError("Provide between 1 and 100,000 numeric values.")
    data = [float(value) for value in values]
    if not all(math.isfinite(value) for value in data):
        raise ValueError("All values must be finite numbers.")
    result: dict[str, Any] = {
        "count": len(data), "sum": sum(data), "mean": statistics.mean(data),
        "median": statistics.median(data), "minimum": min(data), "maximum": max(data),
        "range": max(data) - min(data),
    }
    if len(data) > 1:
        result["population_standard_deviation"] = statistics.pstdev(data)
        result["population_variance"] = statistics.pvariance(data)
        result["sample_standard_deviation"] = statistics.stdev(data)
        result["sample_variance"] = statistics.variance(data)
    try:
        result["mode"] = statistics.mode(data)
    except statistics.StatisticsError:
        result["mode"] = None
    return result
