"""Repository schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RepositoryInspectRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)
    exclusions: list[str] = Field(default_factory=list, max_length=500)
    use_gitignore: bool = True


class LanguageCount(BaseModel):
    language: str
    count: int


class RepositoryInspection(BaseModel):
    path: str
    name: str
    is_git_repo: bool
    git_branch: str | None = None
    can_read: bool
    estimated_file_count: int
    size_bytes: int
    detected_languages: list[LanguageCount]
    default_exclusions: list[str]
    user_exclusions: list[str]
    use_gitignore: bool
    scan_limit_reached: bool
    warnings: list[str]


class RepositoryCreate(BaseModel):
    path: str = Field(min_length=1, max_length=4096)
    name: str | None = Field(default=None, max_length=200)
    exclusions: list[str] = Field(default_factory=list, max_length=500)
    use_gitignore: bool = True
    start_scan: bool = True
    scan_mode: str = Field(default="full", pattern="^(full|incremental)$")


class RepositorySettings(BaseModel):
    exclusions: list[str] = Field(default_factory=list, max_length=500)
    use_gitignore: bool = True
    max_file_size_bytes: int = Field(default=2 * 1024 * 1024, ge=1024, le=64 * 1024 * 1024)


class Repository(BaseModel):
    id: str
    name: str
    root_path: str
    created_at: str
    last_indexed_at: str | None
    fingerprint: str | None
    index_state: str
    settings: RepositorySettings


class RepositorySummary(BaseModel):
    id: str
    name: str
    root_path: str
    created_at: str
    last_indexed_at: str | None
    index_state: str


class PickDirectoryRequest(BaseModel):
    initial_dir: str | None = None


class PickDirectoryResponse(BaseModel):
    path: str | None


class RepositoryList(BaseModel):
    items: list[RepositorySummary]
    total: int
