export type DocSymbol = {
  name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  is_exported: boolean;
};

export type DocModule = {
  path: string;
  language: string | null;
  parse_status: string;
  symbols: DocSymbol[];
  imports: string[];
  exports: string[];
  direct_dependencies: string[];
  reverse_dependencies: string[];
};

export type DocDependency = {
  source: string;
  target: string;
  relationship_type: string;
  line: number;
  evidence: string | null;
};

export type Documentation = {
  repository_id: string;
  project: {
    name: string;
    root_path: string;
    file_count: number;
    source_file_count: number;
    languages: Record<string, number>;
    generated_at: string;
    analysis_run: string | null;
  };
  modules: DocModule[];
  dependencies: DocDependency[];
  external_packages: Record<string, number>;
  cycles: string[][];
  health: {
    total_loc: number;
    function_count: number;
    class_count: number;
    cycle_count: number;
    unresolved_imports: number;
    dependency_hotspots: string[];
  } | null;
  limitations: string[];
  parsed_facts_note: string;
};
