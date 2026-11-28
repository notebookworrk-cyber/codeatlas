"""Analysis schemas."""

from __future__ import annotations

from typing import Any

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
    export_kind: str = "none"
    language: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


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
    parser_version: str = "unknown"
    is_relative: bool
    is_dynamic: bool
    is_type_only: bool
    module: str | None = None
    level: int = 0
    resolution_status: str
    resolution_reason: str | None
    resolution_method: str = "none"
    declared_in: str | None = None
    target_file_id: str | None
    target_path: str | None
    target_paths: list[str] = Field(default_factory=list)
    candidates: list[str]
    bindings: list[dict[str, Any]] = Field(default_factory=list)
    confidence: str


class DependencyOut(BaseModel):
    id: str
    import_id: str = ""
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
    declared: bool = False
    declared_in: str | None = None


class CycleGroup(BaseModel):
    members: list[str]
    size: int
    member_file_ids: list[str] = Field(default_factory=list)
    internal_edges: list[dict[str, str]] = Field(default_factory=list)
    edge_count: int = 0
    detection_status: str = "structural"
    explanation: str = "Structural cycle in the static dependency graph; not a runtime failure."


class AnalysisStartRequest(BaseModel):
    mode: str = Field(default="incremental", pattern="^(incremental|full)$")


class AnalysisStartResponse(BaseModel):
    run_id: str
    repository_id: str
    status: str = "queued"


class AnalysisStatus(BaseModel):
    run_id: str | None = None
    repository_id: str
    kind: str | None = None
    mode: str | None = None
    status: str = "none"
    stage: str | None = None
    progress: dict[str, Any] = Field(default_factory=dict)
    stats: dict[str, Any] = Field(default_factory=dict)
    started_at: str | None = None
    completed_at: str | None = None
    error: str | None = None


class AnalysisErrorOut(BaseModel):
    id: str
    file_id: str | None
    stage: str
    severity: str
    error_type: str
    message: str
    line: int
    column: int


class AnalysisRunDetail(AnalysisStatus):
    report: dict[str, Any] = Field(default_factory=dict)
    errors: list[AnalysisErrorOut] = Field(default_factory=list)
    cycles: list[CycleGroup] = Field(default_factory=list)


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
    # Extended, evidence-based report fields.
    indexed_files: int = 0
    code_files: int = 0
    eligible_files: int = 0
    partial: int = 0
    skipped: int = 0
    resolved_local: int = 0
    external_declared: int = 0
    standard_library: int = 0
    dynamic: int = 0
    parse_errors: int = 0
    languages: dict[str, int] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
