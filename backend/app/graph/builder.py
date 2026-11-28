"""Architecture graph aggregation and scoping."""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dependency import Dependency
from app.models.external_dependency import ExternalDependency
from app.models.file import FileModel
from app.schemas.architecture import ArchitectureGraph, GraphEdge, GraphMeta, GraphNode

MAX_NODES = 500
DEFAULT_NODES = 300


@dataclass
class _Node:
    id: str
    kind: str
    label: str
    path: str
    file_id: str | None = None
    language: str | None = None
    file_count: int = 1
    parse_status: str | None = None
    outgoing: set[str] = field(default_factory=set)
    incoming: set[str] = field(default_factory=set)


@dataclass
class _Edge:
    id: str
    source: str
    target: str
    kind: str
    count: int = 1
    confidence: str = "confirmed"
    evidence_sample: str | None = None
    evidence_line: int | None = None


def _dir_key(path: str, depth: int) -> str:
    parts = path.replace("\\", "/").split("/")
    dir_parts = parts[:-1]
    if depth <= 0 or not dir_parts:
        return ""
    return "/".join(dir_parts[:depth])


def build_architecture_graph(
    session: Session,
    repository_id: str,
    *,
    granularity: str = "directory",
    focus: str | None = None,
    depth: int = 1,
    direction: str = "both",
    include_external: bool = False,
    language: str | None = None,
    directory: str | None = None,
    limit: int = DEFAULT_NODES,
) -> ArchitectureGraph:
    limit = max(1, min(limit, MAX_NODES))
    depth = max(0, min(depth, 8))

    all_files = session.scalars(
        select(FileModel).where(FileModel.repository_id == repository_id).order_by(FileModel.relative_path)
    ).all()

    def selected(f: FileModel) -> bool:
        rel = f.relative_path.replace("\\", "/")
        if language and f.language != language:
            return False
        if directory:
            d = directory.strip("/")
            if not rel.startswith(d + "/") and rel != d:
                return False
        return True

    files = [f for f in all_files if selected(f)]
    path_by_id = {f.id: f.relative_path.replace("\\", "/") for f in files}

    nodes: dict[str, _Node] = {}
    raw_edges: list[tuple[str, str, str, str, int | None, str]] = []

    for f in files:
        rel = path_by_id[f.id]
        if granularity == "directory":
            key = _dir_key(rel, max(1, depth) if focus is None else 1)
            node_id = f"dir:{key}"
            if node_id not in nodes:
                nodes[node_id] = _Node(id=node_id, kind="directory", label=key or "root", path=key, file_count=0)
            nodes[node_id].file_count += 1
        else:
            node_id = f"file:{rel}"
            nodes[node_id] = _Node(
                node_id,
                file_id=f.id,
                kind="file",
                label=f.filename,
                path=rel,
                language=f.language,
                parse_status=f.parse_status,
            )

    deps = session.scalars(select(Dependency).where(Dependency.repository_id == repository_id)).all()
    for d in deps:
        sp = path_by_id.get(d.source_file_id)
        tp = path_by_id.get(d.target_file_id)
        if sp is None or tp is None:
            continue
        if granularity == "directory":
            ddepth = max(1, depth) if focus is None else 1
            skey = f"dir:{_dir_key(sp, ddepth)}"
            tkey = f"dir:{_dir_key(tp, ddepth)}"
        else:
            skey = f"file:{sp}"
            tkey = f"file:{tp}"
        if skey not in nodes or tkey not in nodes:
            continue
        if skey == tkey:
            continue
        raw_edges.append((skey, tkey, d.relationship_type, d.confidence, d.line, d.evidence_text))
        nodes[skey].outgoing.add(tkey)
        nodes[tkey].incoming.add(skey)

    agg: dict[tuple[str, str], _Edge] = {}
    for s, t, kind, confidence, line, evidence in raw_edges:
        pair = (s, t)
        if pair not in agg:
            agg[pair] = _Edge(
                id=f"{s}->{t}",
                source=s,
                target=t,
                kind=kind,
                confidence=confidence,
                evidence_sample=(evidence or None),
                evidence_line=line,
            )
        else:
            agg[pair].count += 1

    # External nodes
    if include_external:
        externals = session.scalars(
            select(ExternalDependency).where(ExternalDependency.repository_id == repository_id)
        ).all()
        for e in externals:
            sp = path_by_id.get(e.source_file_id)
            if sp is None:
                continue
            if granularity == "directory":
                ddepth = max(1, depth) if focus is None else 1
                skey = f"dir:{_dir_key(sp, ddepth)}"
            else:
                skey = f"file:{sp}"
            if skey not in nodes:
                continue
            ext_id = f"ext:{e.package_name}"
            if ext_id not in nodes:
                nodes[ext_id] = _Node(id=ext_id, kind="external", label=e.package_name, path=e.package_name)
            agg[(skey, ext_id)] = _Edge(
                id=f"{skey}->{ext_id}",
                source=skey,
                target=ext_id,
                kind=e.relationship_type,
                confidence="confirmed",
            )
            nodes[skey].outgoing.add(ext_id)
            nodes[ext_id].incoming.add(skey)

    total_nodes = len(nodes)
    total_edges = len(agg)

    # Scoping by focus
    truncated = False
    if focus:
        focus = focus.strip()
        focus_id = f"file:{focus}" if granularity == "file" else f"dir:{_dir_key(focus.rstrip('/'), 1)}"
        if focus_id not in nodes:
            # allow a directory focus to match by prefix
            matches = [n for n in nodes if n.startswith(f"dir:{focus.strip('/')}")]
            if matches:
                focus_id = matches[0]
        allowed_nodes = _bfs(focus_id, depth, direction, nodes, agg) if focus_id in nodes else set()
    else:
        if granularity == "file":
            ranked_nodes = sorted(nodes.values(), key=lambda n: (len(n.incoming) + len(n.outgoing), n.path), reverse=True)
            allowed_nodes = {n.id for n in ranked_nodes[:limit]}
            truncated = len(nodes) > len(allowed_nodes)
        else:
            allowed_nodes = set(nodes)
            truncated = len(nodes) > limit

    if len(allowed_nodes) > limit:
        ranked_ids = sorted(allowed_nodes, key=lambda n: (len(nodes[n].incoming) + len(nodes[n].outgoing), n), reverse=True)
        allowed_nodes = set(ranked_ids[:limit])
        truncated = True

    selected_nodes = [nodes[nid] for nid in sorted(allowed_nodes) if nid in nodes]
    selected_edges = [e for e in agg.values() if e.source in allowed_nodes and e.target in allowed_nodes]
    if len(selected_edges) > limit * 4:
        selected_edges = selected_edges[: limit * 4]
        truncated = True

    out_nodes = [
        GraphNode(
            id=n.id,
            file_id=n.file_id,
            kind=n.kind,
            label=n.label or "(root)",
            path=n.path,
            language=n.language,
            file_count=n.file_count,
            outgoing_count=len(n.outgoing & allowed_nodes),
            incoming_count=len(n.incoming & allowed_nodes),
            parse_status=n.parse_status,
        )
        for n in selected_nodes
    ]
    out_edges = [
        GraphEdge(
            id=e.id,
            source=e.source,
            target=e.target,
            kind=e.kind,
            count=e.count,
            confidence=e.confidence,
            evidence_sample=e.evidence_sample,
            evidence_line=e.evidence_line,
        )
        for e in selected_edges
    ]

    meta = GraphMeta(
        repository_id=repository_id,
        granularity=granularity,
        focus=focus,
        depth=depth,
        direction=direction,
        include_external=include_external,
        total_nodes=total_nodes,
        total_edges=total_edges,
        returned_nodes=len(out_nodes),
        returned_edges=len(out_edges),
        node_limit=limit,
        truncated=truncated,
        limitations=[
            "Static imports only; dynamic imports, reflection and runtime configuration are not full runtime guarantees.",
            "Unresolved imports are not shown as graph edges.",
        ],
    )
    return ArchitectureGraph(nodes=out_nodes, edges=out_edges, meta=meta)


def _bfs(
    focus: str,
    depth: int,
    direction: str,
    nodes: dict[str, _Node],
    edges: dict[tuple[str, str], _Edge],
) -> set[str]:
    adj: dict[str, set[str]] = {n: set() for n in nodes}
    for e in edges.values():
        if direction in ("outgoing", "both"):
            adj.setdefault(e.source, set()).add(e.target)
        if direction in ("incoming", "both"):
            adj.setdefault(e.target, set()).add(e.source)

    seen = {focus}
    frontier = {focus}
    for _ in range(depth):
        nxt: set[str] = set()
        for node in frontier:
            for neighbour in adj.get(node, set()):
                if neighbour not in seen:
                    seen.add(neighbour)
                    nxt.add(neighbour)
        frontier = nxt
        if not frontier:
            break
    return seen
