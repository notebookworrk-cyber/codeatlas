export type SymbolOut = {
  id: string;
  file_id: string;
  name: string;
  qualified_name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  parent_symbol_id: string | null;
  is_exported: boolean;
  visibility: string | null;
  decorators: string[];
  export_kind: string;
  language: string | null;
  metadata: Record<string, unknown>;
};

export type DependencyOut = {
  id: string;
  import_id: string;
  source_file_id: string;
  source_path: string;
  target_file_id: string;
  target_path: string;
  relationship_type: string;
  confidence: string;
  line: number;
  evidence_text: string;
  adapter: string;
};

export type ImportOut = {
  id: string;
  source_file_id: string;
  source_path: string;
  raw_specifier: string;
  imported_names: string[];
  alias: string | null;
  import_kind: string;
  line: number;
  column: number;
  evidence_text: string;
  adapter: string;
  parser_version: string;
  is_relative: boolean;
  is_dynamic: boolean;
  is_type_only: boolean;
  module: string | null;
  level: number;
  resolution_status: string;
  resolution_reason: string | null;
  resolution_method: string;
  declared_in: string | null;
  target_file_id: string | null;
  target_path: string | null;
  target_paths: string[];
  candidates: string[];
  bindings: { imported: string; local: string; kind: string; type_only: boolean }[];
  confidence: string;
};

export type CycleGroup = {
  members: string[];
  size: number;
  member_file_ids: string[];
  internal_edges: { source: string; target: string }[];
  edge_count: number;
  detection_status: string;
  explanation: string;
};

export type AnalysisStatus = {
  run_id: string | null;
  repository_id: string;
  kind: string | null;
  mode: string | null;
  status: string;
  stage: string | null;
  progress: Record<string, unknown>;
  stats: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  error: string | null;
};

export type AnalysisSummary = {
  repository_id: string;
  parsed: number;
  failed: number;
  unsupported: number;
  unresolved: number;
  external: number;
  edges: number;
  symbols: number;
  imports: number;
  cycles: number;
  files_with_cycles: number;
  indexed_files: number;
  code_files: number;
  eligible_files: number;
  partial: number;
  skipped: number;
  resolved_local: number;
  external_declared: number;
  standard_library: number;
  dynamic: number;
  parse_errors: number;
  languages: Record<string, number>;
  limitations: string[];
};
