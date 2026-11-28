"""Language adapter interface."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

PARSE_STATUS_OK = "ok"
PARSE_STATUS_PARTIAL = "partial"
PARSE_STATUS_ERROR = "error"
PARSE_STATUS_UNSUPPORTED = "unsupported"
PARSE_STATUS_BINARY = "binary"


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
    # language-specific
    module: str | None = None
    level: int = 0  # python relative level


@dataclass
class ParseResult:
    symbols: list[SymbolInfo] = field(default_factory=list)
    imports: list[ImportInfo] = field(default_factory=list)
    parse_status: str = PARSE_STATUS_OK
    parse_errors: list[str] = field(default_factory=list)
    language: str = "unknown"
    adapter: str = "unknown"


class LanguageAdapter(Protocol):
    language: str
    adapter_name: str
    extensions: tuple[str, ...]

    def parse(self, *, path: str, text: str) -> ParseResult: ...
