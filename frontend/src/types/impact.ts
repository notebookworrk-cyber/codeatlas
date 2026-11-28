export type ImpactItem = {
  file_id: string;
  path: string;
  level: "direct" | "indirect" | "related";
  distance: number | null;
  reason: string;
  evidence_text: string | null;
  evidence_line: number | null;
  paths: string[][];
};

export type UnresolvedItem = {
  file_id: string;
  path: string;
  raw_specifier: string;
  resolution_status: string;
  reason: string | null;
};

export type ImpactCycle = { members: string[] };

export type ImpactReport = {
  repository_id: string;
  targets: { file_id: string; path: string }[];
  depth: number;
  direct: ImpactItem[];
  indirect: ImpactItem[];
  related: ImpactItem[];
  unresolved: UnresolvedItem[];
  cycles: ImpactCycle[];
  limitations: string[];
  truncated: boolean;
};
