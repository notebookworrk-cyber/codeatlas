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
};

export type DependencyOut = {
  id: string;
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
  is_relative: boolean;
  is_dynamic: boolean;
  is_type_only: boolean;
  resolution_status: string;
  resolution_reason: string | null;
  target_file_id: string | null;
  target_path: string | null;
  candidates: string[];
  confidence: string;
};
