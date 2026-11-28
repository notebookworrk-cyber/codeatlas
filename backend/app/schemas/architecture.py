"""Architecture graph schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class GraphNode(BaseModel):
    id: str
    file_id: str | None = None
    kind: str  # file | directory | external
    label: str
    path: str
    language: str | None = None
    file_count: int = 1
    outgoing_count: int = 0
    incoming_count: int = 0
    parse_status: str | None = None


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    kind: str = "imports"
    count: int = 1
    confidence: str = "confirmed"
    evidence_sample: str | None = None
    evidence_line: int | None = None


class GraphMeta(BaseModel):
    repository_id: str
    granularity: str
    focus: str | None
    depth: int
    direction: str
    include_external: bool
    total_nodes: int
    total_edges: int
    returned_nodes: int
    returned_edges: int
    node_limit: int
    truncated: bool
    limitations: list[str] = Field(default_factory=list)


class ArchitectureGraph(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    meta: GraphMeta
