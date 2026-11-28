export type HealthFinding = {
  type: string;
  severity: string;
  file_id: string | null;
  path: string;
  line: number | null;
  message: string;
  value: number | null;
  evidence: string | null;
};

export type HealthSummary = {
  repository_id: string;
  file_count: number;
  source_file_count: number;
  total_loc: number;
  function_count: number;
  class_count: number;
  average_function_length: number;
  import_count: number;
  dependency_count: number;
  unresolved_imports: number;
  cycle_count: number;
  large_files: number;
  large_functions: number;
  complex_functions: number;
};

export type HealthReport = {
  repository_id: string;
  summary: HealthSummary;
  languages: { language: string; files: number; source_files: number }[];
  hotspots: HealthFinding[];
  findings: HealthFinding[];
  methodology: string[];
  truncated: boolean;
};
