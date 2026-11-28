import dagre from "@dagrejs/dagre";
import { forceCenter, forceLink, forceManyBody, forceSimulation } from "d3-force";
import type { Edge, Node } from "@xyflow/react";

import type { LayoutKind } from "@/types/architecture";

export type PositionedNode = Node<Record<string, unknown>>;

function nodeWidth(node: Node): number {
  return node.type === "dependency" ? 172 : 150;
}
function nodeHeight(): number {
  return 54;
}

export function layoutGraph(nodes: Node[], edges: Edge[], layout: LayoutKind, focusId?: string): Node[] {
  if (!nodes.length) return nodes;
  switch (layout) {
    case "hierarchical":
      return dagreLayout(nodes, edges, "TB");
    case "force":
      return forceLayout(nodes, edges);
    case "grouped":
      return groupedLayout(nodes);
    case "focused":
      return focusedLayout(nodes, edges, focusId);
    default:
      return dagreLayout(nodes, edges, "TB");
  }
}

function dagreLayout(nodes: Node[], edges: Edge[], rankDir: "TB" | "LR"): Node[] {
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({ rankdir: rankDir, nodesep: 40, ranksep: 100, marginx: 40, marginy: 40 });
  for (const n of nodes) g.setNode(n.id, { width: nodeWidth(n), height: nodeHeight() });
  for (const e of edges) g.setEdge(e.source, e.target);
  dagre.layout(g);
  return nodes.map((n) => {
    const pos = g.node(n.id) as { x: number; y: number } | undefined;
    return {
      ...n,
      position: { x: (pos?.x ?? 0) - nodeWidth(n) / 2, y: (pos?.y ?? 0) - nodeHeight() / 2 },
    };
  });
}

function forceLayout(nodes: Node[], edges: Edge[]): Node[] {
  const simNodes = nodes.map((n) => ({ id: n.id, x: 0, y: 0 }));
  const lookup = new Map(simNodes.map((n) => [n.id, n]));
  const simEdges = edges.flatMap((e) => {
    const source = lookup.get(e.source);
    const target = lookup.get(e.target);
    return source && target ? [{ source, target }] : [];
  });

  const sim = forceSimulation(simNodes)
    .force("charge", forceManyBody().strength(-360))
    .force("center", forceCenter(0, 0))
    .force("link", forceLink(simEdges).id((d) => (d as { id: string }).id).distance(160))
    .stop();
  for (let i = 0; i < 260; i++) sim.tick();

  return nodes.map((n) => {
    const p = lookup.get(n.id);
    return { ...n, position: { x: (p?.x ?? 0) - nodeWidth(n) / 2, y: (p?.y ?? 0) - nodeHeight() / 2 } };
  });
}

function groupedLayout(nodes: Node[]): Node[] {
  const groups = new Map<string, number>();
  nodes.forEach((n) => {
    const data = n.data as { path?: string };
    const path = data.path ?? n.id;
    const group = path.includes("/") ? path.split("/")[0] ?? "" : "";
    groups.set(group, (groups.get(group) ?? 0) + 1);
  });
  const sorted = [...groups.keys()].sort();
  const xByGroup = new Map<string, number>();
  let x = 0;
  for (const g of sorted) {
    xByGroup.set(g, x);
    x += Math.max(240, (groups.get(g) ?? 1) * 90);
  }
  const columnCounts = new Map<string, number>();
  return nodes.map((n) => {
    const data = n.data as { path?: string };
    const path = data.path ?? n.id;
    const group = path.includes("/") ? path.split("/")[0] ?? "" : "";
    const idx = columnCounts.get(group) ?? 0;
    columnCounts.set(group, idx + 1);
    return { ...n, position: { x: (xByGroup.get(group) ?? 0) + 40, y: 40 + idx * 84 } };
  });
}

function focusedLayout(nodes: Node[], edges: Edge[], focusId?: string): Node[] {
  if (!focusId) return dagreLayout(nodes, edges, "LR");
  const dist = new Map<string, number>([[focusId, 0]]);
  let changed = true;
  let round = 0;
  while (changed && round < 12) {
    changed = false;
    round += 1;
    for (const e of edges) {
      const a = dist.get(e.source);
      const b = dist.get(e.target);
      if (a !== undefined && b === undefined) { dist.set(e.target, a + 1); changed = true; }
      if (b !== undefined && a === undefined) { dist.set(e.source, b + 1); changed = true; }
    }
  }
  const rings = new Map<number, string[]>();
  for (const n of nodes) {
    const d = dist.get(n.id) ?? 3;
    rings.set(d, [...(rings.get(d) ?? []), n.id]);
  }
  return nodes.map((n) => {
    const d = dist.get(n.id) ?? 3;
    const ring = rings.get(d) ?? [];
    const idx = ring.indexOf(n.id);
    if (d === 0) return { ...n, position: { x: 0, y: 0 } };
    const radius = 190 + d * 150;
    const angle = (Math.PI * 2 * idx) / Math.max(1, ring.length) + d * 0.35;
    return {
      ...n,
      position: { x: Math.cos(angle) * radius - 80, y: Math.sin(angle) * radius - 25 },
    };
  });
}
