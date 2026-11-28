"""Strongly-connected component cycle detection."""

from __future__ import annotations

import networkx as nx


def find_cycles(edges: list[tuple[str, str]]) -> list[list[str]]:
    """Return SCCs with size > 1, plus self-loops. Sorted for determinism."""
    graph: nx.DiGraph = nx.DiGraph()
    for source, target in edges:
        graph.add_edge(source, target)
    cycles: list[list[str]] = []
    for scc in nx.strongly_connected_components(graph):
        members = sorted(scc)
        if len(members) > 1:
            cycles.append(members)
        elif len(members) == 1:
            node = members[0]
            if graph.has_edge(node, node):
                cycles.append(members)
    cycles.sort(key=lambda m: (m[0], len(m)))
    return cycles


def files_in_cycles(edges: list[tuple[str, str]]) -> set[str]:
    return {m for cycle in find_cycles(edges) for m in cycle}
