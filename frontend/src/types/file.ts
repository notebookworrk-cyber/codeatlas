export type FileOut = {
  id: string;
  repository_id: string;
  relative_path: string;
  filename: string;
  extension: string | null;
  language: string | null;
  size: number;
  content_hash: string | null;
  parse_status: string;
  parser_version: string | null;
  analysis_state: string;
  is_binary: boolean;
  is_source: boolean;
  created_at: string;
  updated_at: string;
};

export type FilePage = {
  items: FileOut[];
  total: number;
  page: number;
  page_size: number;
  has_more: boolean;
};

export type TreeNode = {
  name: string;
  relative_path: string;
  kind: "directory" | "file";
  children: TreeNode[];
  language?: string | null;
  size?: number | null;
  parse_status?: string | null;
};

export type FileTree = { root_name: string; repository_id: string; nodes: TreeNode[] };

export type SourceContent = {
  file_id: string;
  relative_path: string;
  language: string | null;
  size: number;
  content: string;
  truncated: boolean;
  line_count: number;
  encoding: string;
};
