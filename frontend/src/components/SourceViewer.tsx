import type { SourceContent } from "@/types/file";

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
              <span className="whitespace-pre px-3 text-fg">{line || " "}</span>
            </div>
          ))}
        </pre>
      </div>
    </div>
  );
}
