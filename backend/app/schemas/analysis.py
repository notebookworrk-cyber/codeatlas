"""Analysis schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SymbolOut(BaseModel):
    id: str
    file_id: str
    name: str
    qualified_name: str
    symbol_type: str
    start_line: int
    end_line: int
    parent_symbol_id: str | None
    is_exported: bool
    visibility: str | None
    decorators: list[str] = Field(default_factory=list)


class ImportOut(BaseModel):
    id: str
    source_file_id: str
    source_path: str
    raw_specifier: str
    imported_names: list[str]
    alias: str | None
    import_kind: str
    line: int
    column: int
    evidence_text: str
    adapter: str
    is_relative: bool
    is_dynamic: bool
    is_type_only: bool
    resolution_status: str
    resolution_reason: str | None
    target_file_id: str | None
    target_path: str | None
    candidates: list[str]
    confidence: str


class DependencyOut(BaseModel):
    id: str
    source_file_id: str
    source_path: str
    target_file_id: str
    target_path: str
    relationship_type: str
    confidence: str
    line: int
    evidence_text: str
    adapter: str


class ExternalDependencyOut(BaseModel):
    id: str
    source_file_id: str
    source_path: str
    package_name: str
    is_builtin: bool
    relationship_type: str


class CycleGroup(BaseModel):
    members: list[str]
    size: int


class AnalysisSummary(BaseModel):
    repository_id: str
    parsed: int
    failed: int
    unsupported: int
    unresolved: int
    external: int
    edges: int
    symbols: int
    imports: int
    cycles: int
    files_with_cycles: int
