"""Deterministic source-shape metrics for patch review reports.

These measures describe syntax-tree changes. They are not maintainability scores.
"""

from __future__ import annotations

import ast
from collections import Counter


def measure_python_source(source: bytes) -> dict[str, int]:
    """Measure source size, control-flow shape, and exact duplicate function bodies."""
    text = source.decode("utf-8")
    tree = ast.parse(text)
    functions = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    branch_points = 0
    for node in ast.walk(tree):
        if isinstance(
            node,
            (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.ExceptHandler),
        ):
            branch_points += 1
        elif isinstance(node, ast.BoolOp):
            branch_points += max(0, len(node.values) - 1)
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            branch_points += sum(len(comprehension.ifs) for comprehension in node.generators)
        elif isinstance(node, ast.Match):
            branch_points += len(node.cases)

    body_counts = Counter(
        ast.dump(ast.Module(body=function.body, type_ignores=[]), include_attributes=False)
        for function in functions
    )
    return {
        "source_bytes": len(source),
        "source_lines": len(text.splitlines()),
        "function_count": len(functions),
        "branch_points": branch_points,
        "max_function_lines": max(
            (function.end_lineno - function.lineno + 1 for function in functions),
            default=0,
        ),
        "exact_duplicate_function_bodies": sum(
            count - 1 for count in body_counts.values() if count > 1
        ),
    }


def compare_python_sources(before: bytes, after: bytes) -> dict[str, object]:
    """Return source-shape metrics and numeric deltas for a candidate patch."""
    before_metrics = measure_python_source(before)
    try:
        after_metrics: dict[str, int] | None = measure_python_source(after)
    except (SyntaxError, UnicodeDecodeError):
        after_metrics = None
    deltas = (
        {name: after_metrics[name] - value for name, value in before_metrics.items()}
        if after_metrics is not None
        else None
    )
    return {
        "scope": "primary Python source file",
        "interpretation": "descriptive syntax metrics; not a quality score or pass/fail gate",
        "before": before_metrics,
        "after": after_metrics,
        "delta": deltas,
    }
