"""Documented complexity measurements (not a code-quality score)."""

from __future__ import annotations

import ast
from dataclasses import dataclass

from tree_sitter import Node, Parser

from app.parsers.treesitter_js import _language_for

PYTHON_CONTROL = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith)

JS_DECISION_TYPES = frozenset(
    {
        "if_statement", "for_statement", "for_in_statement", "of_statement",
        "while_statement", "do_statement", "switch_case", "catch_clause",
        "ternary_expression",
    }
)


@dataclass
class FunctionMetricData:
    name: str
    qualified_name: str
    start_line: int
    end_line: int
    length: int
    cyclomatic: int
    nesting: int
    kind: str


def function_metrics(language: str, path: str, text: str) -> list[FunctionMetricData]:
    if language == "python":
        return _python_metrics(path, text)
    return _js_metrics(language, text)


def _python_metrics(path: str, text: str) -> list[FunctionMetricData]:
    try:
        tree = ast.parse(text, filename=path)
    except (SyntaxError, ValueError):
        return []

    out: list[FunctionMetricData] = []

    def visit(node: ast.AST, parent_qual: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = f"{parent_qual}.{child.name}" if parent_qual else child.name
                out.append(
                    FunctionMetricData(
                        name=child.name,
                        qualified_name=qual,
                        start_line=child.lineno,
                        end_line=child.end_lineno or child.lineno,
                        length=(child.end_lineno or child.lineno) - child.lineno + 1,
                        cyclomatic=1 + _python_decisions(child),
                        nesting=_python_nesting(child),
                        kind="async_function" if isinstance(child, ast.AsyncFunctionDef) else "function",
                    )
                )
                visit(child, qual)
            elif isinstance(child, ast.ClassDef):
                visit(child, f"{parent_qual}.{child.name}" if parent_qual else child.name)
            else:
                visit(child, parent_qual)

    visit(tree, "")
    return out


def _python_decisions(node: ast.AST) -> int:
    count = 0
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.Assert)):
            count += 1
        elif isinstance(child, ast.BoolOp):
            count += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            count += len(child.ifs)
        elif isinstance(child, ast.Match):
            count += len(child.cases)
    # Do not count decisions belonging to nested functions.
    nested = 0
    for child in ast.walk(node):
        if child is node:
            continue
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nested += 1 + _python_decisions(child)
    return max(0, count - nested)


def _python_nesting(node: ast.AST, current: int = 0) -> int:
    depth = current
    for child in ast.iter_child_nodes(node):
        if isinstance(child, PYTHON_CONTROL):
            depth = max(depth, _python_nesting(child, current + 1))
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        else:
            depth = max(depth, _python_nesting(child, current))
    return depth


def _js_metrics(language: str, text: str) -> list[FunctionMetricData]:
    try:
        parser = Parser(_language_for(language))
        root = parser.parse(text.encode("utf-8", errors="replace")).root_node
    except Exception:  # noqa: BLE001
        return []

    out: list[FunctionMetricData] = []

    def visit(node: Node) -> None:
        for child in node.children:
            visit(child)

        if node.type in ("function_declaration", "method_definition", "arrow_function", "function_expression", "generator_function_declaration"):
            name = _js_name(node)
            decisions = _js_decisions(node)
            out.append(
                FunctionMetricData(
                    name=name,
                    qualified_name=name,
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1,
                    length=node.end_point[0] - node.start_point[0] + 1,
                    cyclomatic=1 + decisions,
                    nesting=_js_nesting(node),
                    kind=node.type,
                )
            )

    visit(root)
    return out


def _js_name(node: Node) -> str:
    name = node.child_by_field_name("name")
    if name is not None and name.text is not None:
        return name.text.decode("utf-8", errors="replace")
    parent = node.parent
    if parent is not None and parent.type == "variable_declarator":
        n = parent.child_by_field_name("name")
        if n is not None and n.text is not None:
            return n.text.decode("utf-8", errors="replace")
    return "<anonymous>"


def _js_decisions(node: Node) -> int:
    count = 0

    def walk(n: Node) -> None:
        nonlocal count
        for child in n.children:
            if child.type in JS_DECISION_TYPES:
                count += 1
            elif child.type in ("binary_expression", "augmented_assignment_expression"):
                text = child.text.decode("utf-8", errors="replace") if child.text else ""
                if "&&" in text or "||" in text or "??" in text:
                    count += 1
            walk(child)

    walk(node)
    return count


def _js_nesting(node: Node, current: int = 0) -> int:
    depth = current
    for child in node.children:
        if child.type in JS_DECISION_TYPES:
            depth = max(depth, _js_nesting(child, current + 1))
        elif child.type in ("function_declaration", "arrow_function", "method_definition", "function_expression"):
            continue
        else:
            depth = max(depth, _js_nesting(child, current))
    return depth
