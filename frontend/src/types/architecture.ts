export type GraphNode = {
  id: string;
  file_id: string | null;
  kind: "file" | "directory" | "external";
  label: string;
  path: string;
  language: string | null;
  file_count: number;
  outgoing_count: number;
  incoming_count: number;
  parse_status: string | null;
};

export type GraphEdge = {
  id: string;
  source: string;
  target: string;
  kind: string;
  count: number;
  confidence: string;
  evidence_sample: string | null;
  evidence_line: number | null;
};

export type GraphMeta = {
  repository_id: string;
  granularity: string;
  focus: string | null;
  depth: number;
  direction: string;
  include_external: boolean;
  total_nodes: number;
  total_edges: number;
  returned_nodes: number;
  returned_edges: number;
  node_limit: number;
  truncated: boolean;
  limitations: string[];
};

export type ArchitectureGraph = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  meta: GraphMeta;
};

export type LayoutKind = "hierarchical" | "force" | "grouped" | "focused";
