"""Global search schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SearchResult(BaseModel):
    kind: str  # file | symbol | import | dependency
    title: str
    subtitle: str
    file_id: str | None = None
    line: int | None = None
    repository_id: str


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult] = Field(default_factory=list)
    truncated: bool = False


class UpdateSettingsRequest(BaseModel):
    exclusions: list[str] | None = None
    use_gitignore: bool | None = None
    max_file_size_bytes: int | None = Field(default=None, ge=1024, le=64 * 1024 * 1024)
