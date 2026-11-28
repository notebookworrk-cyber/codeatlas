export type SearchResult = {
  kind: "file" | "symbol" | "import" | "dependency";
  title: string;
  subtitle: string;
  file_id: string | null;
  line: number | null;
  repository_id: string;
};

export type SearchResponse = {
  query: string;
  results: SearchResult[];
  truncated: boolean;
};
