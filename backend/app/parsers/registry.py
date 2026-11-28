"""Language adapter registry."""

from __future__ import annotations

from typing import Any

from app.parsers.base import ParseResult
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
    adapter = adapter_for(language)
    if adapter is None:
        return ParseResult(
            parse_status="unsupported",
            parse_errors=[f"No adapter for language: {language}"],
            language=language or "unknown",
            adapter="none",
        )
    result: ParseResult = adapter.parse(path=path, text=text)
    return result
