export type LanguageCount = { language: string; count: number };

export type RepositorySettings = {
  exclusions: string[];
  use_gitignore: boolean;
  max_file_size_bytes: number;
};

export type RepositorySummary = {
  id: string;
  name: string;
  root_path: string;
  created_at: string;
  last_indexed_at: string | null;
  index_state: string;
};

export type Repository = RepositorySummary & {
  fingerprint: string | null;
  settings: RepositorySettings;
};

export type RepositoryInspection = {
  path: string;
  name: string;
  is_git_repo: boolean;
  git_branch: string | null;
  can_read: boolean;
  estimated_file_count: number;
  size_bytes: number;
  detected_languages: LanguageCount[];
  default_exclusions: string[];
  user_exclusions: string[];
  use_gitignore: boolean;
  scan_limit_reached: boolean;
  warnings: string[];
};

export type ScanStatus = {
  run_id: string | null;
  repository_id: string;
  status: string;
  mode: string | null;
  phase: string | null;
  progress: Record<string, unknown>;
  stats: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  error: string | null;
};
