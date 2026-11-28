"""SVG export of the actual stored architecture graph (no fabricated edges)."""

from __future__ import annotations

import html

from app.schemas.architecture import ArchitectureGraph

NODE_W = 180
NODE_H = 54
COL_GAP = 260
ROW_GAP = 86


def graph_to_svg(graph: ArchitectureGraph) -> str:
    if not graph.nodes:
        return '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="80"><text x="12" y="40" fill="#959cab" font-family="monospace">No graph nodes</text></svg>'

    depth: dict[str, int] = {}
    for node in graph.nodes:
        depth[node.id] = 0
    for _ in range(12):
        changed = False
        for e in graph.edges:
            if e.source in depth and e.target in depth:
                candidate = depth[e.source] + 1
                if candidate <= 8 and candidate > depth[e.target]:
                    depth[e.target] = candidate
                    changed = True
        if not changed:
            break

    rows: dict[int, list[str]] = {}
    for node in graph.nodes:
        d = min(depth.get(node.id, 0), 8)
        rows.setdefault(d, []).append(node.id)
    for ids in rows.values():
        ids.sort()

    positions: dict[str, tuple[float, float]] = {}
    for d, ids in rows.items():
        for i, nid in enumerate(ids):
            positions[nid] = (40 + d * COL_GAP, 40 + i * ROW_GAP)

    max_d = max(rows) if rows else 0
    max_row = max((len(v) for v in rows.values()), default=1)
    width = 80 + max_d * COL_GAP + NODE_W
    height = 80 + max_row * ROW_GAP

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#8c9bfa"/></marker></defs>',
        f'<rect width="{width}" height="{height}" fill="#101116"/>',
    ]

    for e in graph.edges:
        if e.source not in positions or e.target not in positions:
            continue
        x1, y1 = positions[e.source]
        x2, y2 = positions[e.target]
        sx, sy = x1 + NODE_W, y1 + NODE_H / 2
        tx, ty = x2 - 6, y2 + NODE_H / 2
        color = "#8c9bfa" if e.confidence == "confirmed" else "#687181"
        dash = '' if e.confidence == "confirmed" else ' stroke-dasharray="4 3"'
        mid = (sx + tx) / 2
        parts.append(
            f'<path d="M {sx:.1f} {sy:.1f} C {mid:.1f} {sy:.1f}, {mid:.1f} {ty:.1f}, {tx:.1f} {ty:.1f}" '
            f'fill="none" stroke="{color}" stroke-width="1.3"{dash} marker-end="url(#arrow)"/>'
        )

    for node in graph.nodes:
        if node.id not in positions:
            continue
        x, y = positions[node.id]
        color = "#8c9bfa" if node.kind == "file" else ("#42b883" if node.kind == "directory" else "#687181")
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{NODE_W}" height="{NODE_H}" rx="7" fill="#181a21" stroke="{color}" stroke-width="1"/>'
        )
        label = html.escape(node.label[:28])
        path = html.escape(node.path[:28])
        parts.append(
            f'<text x="{x + 10:.1f}" y="{y + 22:.1f}" fill="#f4f5f7" font-family="monospace" font-size="11">{label}</text>'
        )
        parts.append(
            f'<text x="{x + 10:.1f}" y="{y + 40:.1f}" fill="#687181" font-family="monospace" font-size="9">{path}</text>'
        )

    parts.append("</svg>")
    return "".join(parts)
