"""Evidence-based change impact analysis (reverse dependency traversal)."""

from __future__ import annotations

from collections import deque

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.graph.cycles import find_cycles
from app.models.dependency import Dependency
from app.models.file import FileModel
from app.models.import_ import ImportModel
from app.schemas.impact import (
    ImpactCycle,
    ImpactItem,
    ImpactReport,
    ImpactTarget,
    UnresolvedItem,
)

MAX_AFFECTED = 1000
MAX_UNRESOLVED = 100

LIMITATIONS = [
    "Static analysis only; dynamic imports, reflection, dependency injection, runtime configuration and generated modules may be missed.",
    "A listed module is potentially affected because it imports the selected file; this is not a guarantee of runtime failure.",
    "Unresolved imports may hide additional dependents.",
    "External packages and unsupported languages are not traversed.",
]


def analyze_impact(
    session: Session,
    repository_id: str,
    file_ids: list[str],
    *,
    depth: int = 3,
    include_unresolved: bool = True,
) -> ImpactReport:
    all_files = session.scalars(
        select(FileModel).where(FileModel.repository_id == repository_id)
    ).all()
    by_id = {f.id: f for f in all_files}
    path_of = {f.id: f.relative_path.replace("\\", "/") for f in all_files}

    targets = [fid for fid in dict.fromkeys(file_ids) if fid in by_id]
    if not targets:
        return ImpactReport(repository_id=repository_id, targets=[], depth=depth, limitations=LIMITATIONS)

    deps = session.scalars(select(Dependency).where(Dependency.repository_id == repository_id)).all()

    # Reverse adjacency: target <- sources (who imports this file).
    reverse: dict[str, list[Dependency]] = {}
    for d in deps:
        reverse.setdefault(d.target_file_id, []).append(d)

    # BFS over reverse edges.
    distance: dict[str, int] = {}
    predecessor: dict[str, tuple[str, Dependency]] = {}
    queue: deque[str] = deque()
    for t in targets:
        distance[t] = 0
        queue.append(t)

    while queue:
        node = queue.popleft()
        d0 = distance[node]
        if d0 >= depth:
            continue
        for edge in reverse.get(node, []):
            src = edge.source_file_id
            if src in distance:
                continue
            distance[src] = d0 + 1
            predecessor[src] = (node, edge)
            queue.append(src)

    affected = [fid for fid, dist in distance.items() if dist > 0 and fid not in targets]
    truncated = False
    if len(affected) > MAX_AFFECTED:
        affected = affected[:MAX_AFFECTED]
        truncated = True

    direct: list[ImpactItem] = []
    indirect: list[ImpactItem] = []
    target_set = set(targets)

    for fid in affected:
        dist = distance[fid]
        edge = predecessor[fid][1]
        chain = _shortest_path(fid, target_set, predecessor, path_of)
        reason = (
            f"Potentially affected: this module imports the selected file ({path_of.get(edge.target_file_id, '')})."
        )
        item = ImpactItem(
            file_id=fid,
            path=path_of.get(fid, ""),
            level="direct" if dist == 1 else "indirect",
            distance=dist,
            reason=reason,
            evidence_text=edge.evidence_text or None,
            evidence_line=edge.line,
            paths=[chain] if chain else [],
        )
        (direct if dist == 1 else indirect).append(item)

    direct.sort(key=lambda i: i.path)
    indirect.sort(key=lambda i: (i.distance or 0, i.path))

    # Related: co-members of selected files in dependency cycles.
    edges_by_path = [
        (path_of.get(d.source_file_id, d.source_file_id), path_of.get(d.target_file_id, d.target_file_id))
        for d in deps
    ]
    cycle_groups = find_cycles(edges_by_path)
    related_paths: set[str] = set()
    selected_paths = {path_of[t] for t in targets}
    affected_paths = {i.path for i in direct + indirect}
    related_cycles: list[ImpactCycle] = []
    for group in cycle_groups:
        if selected_paths.intersection(group) or affected_paths.intersection(group):
            related_cycles.append(ImpactCycle(members=group))
            related_paths.update(group)
    related = [
        ImpactItem(
            file_id=next((fid for fid, p in path_of.items() if p == pth), ""),
            path=pth,
            level="related",
            reason="Shares a circular dependency group with a selected file or a potentially affected module.",
        )
        for pth in sorted(related_paths - selected_paths - affected_paths)
    ]

    unresolved: list[UnresolvedItem] = []
    if include_unresolved:
        rows = session.scalars(
            select(ImportModel)
            .where(
                ImportModel.repository_id == repository_id,
                ImportModel.resolution_status.in_(["unresolved", "ambiguous", "dynamic_unresolved", "unsupported"]),
            )
            .limit(MAX_UNRESOLVED)
        ).all()
        unresolved = [
            UnresolvedItem(
                file_id=r.source_file_id,
                path=path_of.get(r.source_file_id, ""),
                raw_specifier=r.raw_specifier,
                resolution_status=r.resolution_status,
                reason=r.resolution_reason,
            )
            for r in rows
        ]

    return ImpactReport(
        repository_id=repository_id,
        targets=[ImpactTarget(file_id=t, path=path_of.get(t, "")) for t in targets],
        depth=depth,
        direct=direct,
        indirect=indirect,
        related=related,
        unresolved=unresolved,
        cycles=related_cycles,
        limitations=LIMITATIONS,
        truncated=truncated,
    )


def _shortest_path(
    start: str,
    targets: set[str],
    predecessor: dict[str, tuple[str, Dependency]],
    path_of: dict[str, str],
) -> list[str]:
    chain = [path_of.get(start, start)]
    current = start
    seen = {start}
    while current not in targets:
        prev = predecessor.get(current)
        if prev is None:
            break
        current = prev[0]
        if current in seen:
            break
        seen.add(current)
        chain.append(path_of.get(current, current))
    return chain
