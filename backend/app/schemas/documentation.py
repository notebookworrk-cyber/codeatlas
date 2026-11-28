"""Generated documentation schemas. All values come from stored analysis."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DocProject(BaseModel):
    name: str
    root_path: str
    file_count: int
    source_file_count: int
    languages: dict[str, int]
    generated_at: str
    analysis_run: str | None = None


class DocSymbol(BaseModel):
    name: str
    symbol_type: str
    start_line: int
    end_line: int
    is_exported: bool


class DocModule(BaseModel):
    path: str
    language: str | None
    parse_status: str
    symbols: list[DocSymbol] = Field(default_factory=list)
    imports: list[str] = Field(default_factory=list)
    exports: list[str] = Field(default_factory=list)
    direct_dependencies: list[str] = Field(default_factory=list)
    reverse_dependencies: list[str] = Field(default_factory=list)


class DocDependency(BaseModel):
    source: str
    target: str
    relationship_type: str
    line: int
    evidence: str | None


class DocHealth(BaseModel):
    total_loc: int
    function_count: int
    class_count: int
    cycle_count: int
    unresolved_imports: int
    dependency_hotspots: list[str] = Field(default_factory=list)


class Documentation(BaseModel):
    repository_id: str
    project: DocProject
    modules: list[DocModule] = Field(default_factory=list)
    dependencies: list[DocDependency] = Field(default_factory=list)
    external_packages: dict[str, int] = Field(default_factory=dict)
    cycles: list[list[str]] = Field(default_factory=list)
    health: DocHealth | None = None
    limitations: list[str] = Field(default_factory=list)
    parsed_facts_note: str = "All symbols, dependencies and metrics below are derived from stored static analysis evidence. No AI-generated descriptions are used."
