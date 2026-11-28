"""File schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class FileOut(BaseModel):
    id: str
    repository_id: str
    relative_path: str
    filename: str
    extension: str | None
    language: str | None
    size: int
    content_hash: str | None
    parse_status: str
    parser_version: str | None = None
    analysis_state: str = "pending"
    is_binary: bool
    is_source: bool
    created_at: str
    updated_at: str


class FilePage(BaseModel):
    items: list[FileOut]
    total: int
    page: int
    page_size: int
    has_more: bool


class TreeNode(BaseModel):
    name: str
    relative_path: str
    kind: str  # 'directory' | 'file'
    children: list[TreeNode] = Field(default_factory=list)
    language: str | None = None
    size: int | None = None
    parse_status: str | None = None


class FileTree(BaseModel):
    root_name: str
    repository_id: str
    nodes: list[TreeNode]


class SourceContent(BaseModel):
    file_id: str
    relative_path: str
    language: str | None
    size: int
    content: str
    truncated: bool
    line_count: int
    encoding: str


TreeNode.model_rebuild()
