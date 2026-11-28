"""Language adapter interface and typed parse results.

A parse result is evidence, not a claim. It records exactly what the adapter
observed, the parser version that produced it, and structured issues so that
partial results are never silently presented as complete.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

# Canonical parse outcomes. These are mirrored in the database and API.
PARSE_STATUS_SUCCESS = "success"
PARSE_STATUS_PARTIAL = "partial"
PARSE_STATUS_FAILED = "failed"
PARSE_STATUS_UNSUPPORTED = "unsupported"
PARSE_STATUS_SKIPPED = "skipped"

ALL_PARSE_STATUSES = frozenset(
    {
        PARSE_STATUS_SUCCESS,
        PARSE_STATUS_PARTIAL,
        PARSE_STATUS_FAILED,
        PARSE_STATUS_UNSUPPORTED,
        PARSE_STATUS_SKIPPED,
    }
)


@dataclass(frozen=True)
class ParseIssue:
    """A structured parser diagnostic with a source location."""

    message: str
    line: int = 0
    column: int = 0
    severity: str = "error"
    code: str | None = None


@dataclass(frozen=True)
class ImportBinding:
    """One imported name and the local identifier it binds to."""

    imported: str
    local: str
    kind: str = "named"
    type_only: bool = False


@dataclass
class SymbolInfo:
    name: str
    qualified_name: str
    symbol_type: str
    start_line: int
    end_line: int
    parent_qualified_name: str | None = None
    is_exported: bool = False
    visibility: str | None = None
    decorators: list[str] = field(default_factory=list)
    export_kind: str = "none"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ImportInfo:
    raw_specifier: str
    imported_names: list[str]
    alias: str | None
    import_kind: str
    line: int
    column: int
    evidence_text: str
    adapter: str
    is_relative: bool = False
    is_dynamic: bool = False
    is_type_only: bool = False
    # Language-specific resolution hints.
    module: str | None = None
    level: int = 0
    bindings: list[ImportBinding] = field(default_factory=list)
    parser_version: str = ""


@dataclass
class ParseResult:
    path: str = ""
    symbols: list[SymbolInfo] = field(default_factory=list)
    imports: list[ImportInfo] = field(default_factory=list)
    parse_status: str = PARSE_STATUS_SUCCESS
    parse_errors: list[str] = field(default_factory=list)
    issues: list[ParseIssue] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    language: str = "unknown"
    adapter: str = "unknown"
    parser_version: str = "unknown"

    def add_issue(self, issue: ParseIssue) -> None:
        self.issues.append(issue)
        self.parse_errors.append(issue.message)


class LanguageAdapter(Protocol):
    language: str
    adapter_name: str
    parser_version: str
    extensions: tuple[str, ...]

    def parse(self, *, path: str, text: str) -> ParseResult: ...
