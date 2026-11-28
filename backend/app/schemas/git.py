"""Git intelligence schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class GitBranch(BaseModel):
    name: str
    is_current: bool
    commit: str


class GitStatus(BaseModel):
    is_repo: bool
    branch: str | None
    detached: bool
    head_sha: str | None
    head_message: str | None
    head_author: str | None
    head_date: str | None
    modified: list[str] = Field(default_factory=list)
    staged: list[str] = Field(default_factory=list)
    untracked: list[str] = Field(default_factory=list)
    clean: bool
    branches: list[GitBranch] = Field(default_factory=list)
    error: str | None = None


class CommitOut(BaseModel):
    sha: str
    short: str
    author: str
    author_email: str
    date: str
    message: str
    parents: list[str]


class CommitPage(BaseModel):
    items: list[CommitOut]
    page: int
    page_size: int
    has_more: bool


class ChangedFile(BaseModel):
    path: str
    old_path: str | None = None
    status: str
    patch: str | None = None
    patch_truncated: bool = False


class CommitDetail(BaseModel):
    commit: CommitOut
    files: list[ChangedFile]


class CompareResult(BaseModel):
    base: str
    head: str
    base_short: str
    head_short: str
    changes: list[ChangedFile]
    added: int
    modified: int
    deleted: int
    renamed: int
    truncated: bool


class ArchitectureDelta(BaseModel):
    base: str
    head: str
    added_nodes: list[str] = Field(default_factory=list)
    removed_nodes: list[str] = Field(default_factory=list)
    added_edges: list[list[str]] = Field(default_factory=list)
    removed_edges: list[list[str]] = Field(default_factory=list)
    new_cycles: list[list[str]] = Field(default_factory=list)
    removed_cycles: list[list[str]] = Field(default_factory=list)
    analyzed_base_files: int = 0
    analyzed_head_files: int = 0
    truncated: bool = False
    limitations: list[str] = Field(default_factory=list)


class CompareRequest(BaseModel):
    base: str = Field(min_length=1, max_length=200)
    head: str = Field(min_length=1, max_length=200)
    include_architecture: bool = False
