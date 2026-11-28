import type { ReactNode } from "react";

import type { SourceContent } from "@/types/file";

const PY_KEYWORDS = new Set(["def", "class", "return", "import", "from", "if", "else", "elif", "for", "while", "try", "except", "with", "as", "in", "not", "and", "or", "None", "True", "False", "async", "await", "raise", "yield", "lambda", "pass"]);
const JS_KEYWORDS = new Set(["const", "let", "var", "function", "return", "import", "export", "from", "default", "class", "extends", "new", "if", "else", "for", "while", "try", "catch", "await", "async", "type", "interface", "enum", "true", "false", "null", "undefined"]);

const TOKEN = /(\/\/[^\n]*|#[^\n]*|'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|`[^`]*`|\b\d+(?:\.\d+)?\b|\b[A-Za-z_$][A-Za-z0-9_$]*\b)/g;

function tokenClass(token: string, language: string | null): string {
  if (token.startsWith("//") || token.startsWith("#")) return "text-muted italic";
  if (/^['"`]/.test(token)) return "text-success";
  if (/^\d/.test(token)) return "text-warning";
  const set = language === "python" ? PY_KEYWORDS : JS_KEYWORDS;
  return set.has(token) ? "text-accent" : "";
}

function highlight(line: string, language: string | null): ReactNode[] {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of line.matchAll(TOKEN)) {
    const index = match.index ?? 0;
    if (index > last) parts.push(line.slice(last, index));
    const token = match[0] ?? "";
    parts.push(<span key={`${index}-${token}`} className={tokenClass(token, language)}>{token}</span>);
    last = index + token.length;
  }
  if (last < line.length) parts.push(line.slice(last));
  return parts;
}

export function SourceViewer({ source, loading }: { source: SourceContent | undefined; loading?: boolean }) {
  if (loading) {
    return <div className="p-4 text-[12px] text-muted">Loading source…</div>;
  }
  if (!source) {
    return <div className="p-4 text-[12px] text-muted">Select a file to view its source.</div>;
  }
  const lines = source.content.split("\n");
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between border-b border-border px-4 py-2 text-[11px] text-muted">
        <span className="truncate font-mono">{source.relative_path}</span>
        <span className="tabular font-mono">
          {source.line_count} lines · {source.encoding}
          {source.truncated ? " · truncated" : ""}
        </span>
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        <pre className="font-mono text-[12px] leading-[1.55]">
          {lines.map((line, i) => (
            <div key={i} className="flex hover:bg-hover">
              <span className="sticky left-0 w-12 shrink-0 select-none border-r border-border bg-surface px-2 text-right tabular text-muted">
                {i + 1}
              </span>
              <span className="whitespace-pre px-3 text-fg">{line ? highlight(line, source.language) : " "}</span>
            </div>
          ))}
        </pre>
      </div>
    </div>
  );
}
