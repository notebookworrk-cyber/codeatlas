"""Language adapter registry."""

from __future__ import annotations

from typing import Any

from app.parsers.base import PARSE_STATUS_UNSUPPORTED, ParseIssue, ParseResult
from app.parsers.python_ast import PythonAstAdapter
from app.parsers.treesitter_js import JavaScriptAdapter, JSXAdapter, TSXAdapter, TypeScriptAdapter

ADAPTERS: dict[str, Any] = {
    "python": PythonAstAdapter(),
    "javascript": JavaScriptAdapter(),
    "jsx": JSXAdapter(),
    "typescript": TypeScriptAdapter(),
    "tsx": TSXAdapter(),
}

SUPPORTED_LANGUAGES = tuple(sorted(ADAPTERS))


def adapter_for(language: str | None) -> Any | None:
    if not language:
        return None
    return ADAPTERS.get(language)


def parse_source(*, language: str | None, path: str, text: str) -> ParseResult:
    """Parse with per-file error isolation. A parser crash never kills a run."""
    adapter = adapter_for(language)
    if adapter is None:
        result = ParseResult(
            path=path,
            parse_status=PARSE_STATUS_UNSUPPORTED,
            language=language or "unknown",
            adapter="none",
            parser_version="none",
        )
        result.add_issue(ParseIssue(message=f"No parser adapter for language: {language}", code="unsupported_language"))
        return result
    try:
        parsed: ParseResult = adapter.parse(path=path, text=text)
    except Exception as exc:  # noqa: BLE001
        parsed = ParseResult(
            path=path,
            parse_status="failed",
            language=language or "unknown",
            adapter=getattr(adapter, "adapter_name", "unknown"),
            parser_version=getattr(adapter, "parser_version", "unknown"),
        )
        parsed.add_issue(ParseIssue(message=f"{type(exc).__name__}: {exc}", code="parser_crash"))
    return parsed
