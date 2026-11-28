"""Code health schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthFinding(BaseModel):
    type: str
    severity: str
    file_id: str | None
    path: str
    line: int | None
    message: str
    value: float | None = None
    evidence: str | None = None


class LanguageMetric(BaseModel):
    language: str
    files: int
    source_files: int


class HealthSummary(BaseModel):
    repository_id: str
    file_count: int
    source_file_count: int
    total_loc: int
    function_count: int
    class_count: int
    average_function_length: float
    import_count: int
    dependency_count: int
    unresolved_imports: int
    cycle_count: int
    large_files: int
    large_functions: int
    complex_functions: int


class HealthReport(BaseModel):
    repository_id: str
    summary: HealthSummary
    languages: list[LanguageMetric] = Field(default_factory=list)
    hotspots: list[HealthFinding] = Field(default_factory=list)
    findings: list[HealthFinding] = Field(default_factory=list)
    methodology: list[str] = Field(default_factory=list)
    truncated: bool = False
