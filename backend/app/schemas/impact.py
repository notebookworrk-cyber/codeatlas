"""Change impact analysis schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ImpactRequest(BaseModel):
    file_ids: list[str] = Field(min_length=1, max_length=20)
    depth: int = Field(default=3, ge=1, le=8)
    include_unresolved: bool = True


class ImpactTarget(BaseModel):
    file_id: str
    path: str


class ImpactItem(BaseModel):
    file_id: str
    path: str
    level: str  # direct | indirect | related
    distance: int | None = None
    reason: str
    evidence_text: str | None = None
    evidence_line: int | None = None
    paths: list[list[str]] = Field(default_factory=list)


class UnresolvedItem(BaseModel):
    file_id: str
    path: str
    raw_specifier: str
    resolution_status: str
    reason: str | None


class ImpactCycle(BaseModel):
    members: list[str]


class ImpactReport(BaseModel):
    repository_id: str
    targets: list[ImpactTarget]
    depth: int
    direct: list[ImpactItem] = Field(default_factory=list)
    indirect: list[ImpactItem] = Field(default_factory=list)
    related: list[ImpactItem] = Field(default_factory=list)
    unresolved: list[UnresolvedItem] = Field(default_factory=list)
    cycles: list[ImpactCycle] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    truncated: bool = False
