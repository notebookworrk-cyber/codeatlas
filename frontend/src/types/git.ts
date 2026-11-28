export type GitBranch = { name: string; is_current: boolean; commit: string };

export type GitStatus = {
  is_repo: boolean;
  branch: string | null;
  detached: boolean;
  head_sha: string | null;
  head_message: string | null;
  head_author: string | null;
  head_date: string | null;
  modified: string[];
  staged: string[];
  untracked: string[];
  clean: boolean;
  branches: GitBranch[];
  error: string | null;
};

export type CommitOut = {
  sha: string;
  short: string;
  author: string;
  author_email: string;
  date: string;
  message: string;
  parents: string[];
};

export type CommitPage = {
  items: CommitOut[];
  page: number;
  page_size: number;
  has_more: boolean;
};

export type ChangedFile = {
  path: string;
  old_path: string | null;
  status: string;
  patch: string | null;
  patch_truncated: boolean;
};

export type CommitDetail = { commit: CommitOut; files: ChangedFile[] };

export type CompareResult = {
  base: string;
  head: string;
  base_short: string;
  head_short: string;
  changes: ChangedFile[];
  added: number;
  modified: number;
  deleted: number;
  renamed: number;
  truncated: boolean;
};

export type ArchitectureDelta = {
  base: string;
  head: string;
  added_nodes: string[];
  removed_nodes: string[];
  added_edges: string[][];
  removed_edges: string[][];
  new_cycles: string[][];
  removed_cycles: string[][];
  analyzed_base_files: number;
  analyzed_head_files: number;
  truncated: boolean;
  limitations: string[];
};
