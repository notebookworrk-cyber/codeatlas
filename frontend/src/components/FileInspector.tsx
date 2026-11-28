import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useState } from "react";

import { StatusBadge } from "@/components/StatusBadge";
import { apiGet } from "@/services/api";
import type { DependencyOut, ImportOut, SymbolOut } from "@/types/analysis";
import type { FileOut } from "@/types/file";

type Tab = "symbols" | "imports" | "dependencies" | "dependents";

const TABS: Tab[] = ["symbols", "imports", "dependencies", "dependents"];

export function FileInspector({ repoId, file, onClose }: { repoId: string; file: FileOut | null; onClose: () => void }) {
  const [tab, setTab] = useState<Tab>("symbols");
  const fileId = file?.id ?? "";

  const symbols = useQuery({
    queryKey: ["file-symbols", repoId, fileId],
    queryFn: () => apiGet<SymbolOut[]>(`/api/repositories/${repoId}/files/${fileId}/symbols`),
    enabled: Boolean(fileId),
  });
  const imports = useQuery({
    queryKey: ["file-imports", repoId, fileId],
    queryFn: () => apiGet<ImportOut[]>(`/api/repositories/${repoId}/files/${fileId}/imports`),
    enabled: Boolean(fileId),
  });
  const dependencies = useQuery({
    queryKey: ["file-deps", repoId, fileId],
    queryFn: () => apiGet<DependencyOut[]>(`/api/repositories/${repoId}/files/${fileId}/dependencies?direction=outgoing`),
    enabled: Boolean(fileId) && (tab === "dependencies" || tab === "dependents"),
  });
  const dependents = useQuery({
    queryKey: ["file-dependents", repoId, fileId],
    queryFn: () => apiGet<DependencyOut[]>(`/api/repositories/${repoId}/files/${fileId}/dependents`),
    enabled: Boolean(fileId) && tab === "dependents",
  });

  if (!file) {
    return (
      <aside className="w-[340px] shrink-0 border-l border-border bg-sidebar p-4 text-[12px] text-muted">
        Select a file to inspect its symbols, imports and dependency evidence.
      </aside>
    );
  }

  const activeQuery = tab === "symbols" ? symbols : tab === "imports" ? imports : tab === "dependencies" ? dependencies : dependents;

  return (
    <aside className="flex w-[360px] shrink-0 flex-col border-l border-border bg-sidebar">
      <div className="flex items-start justify-between gap-2 border-b border-border p-3">
        <div className="min-w-0">
          <div className="truncate font-mono text-[13px] font-semibold text-fg">{file.filename}</div>
          <div className="break-all font-mono text-[10px] text-muted">{file.relative_path}</div>
          <div className="mt-2 flex flex-wrap gap-1">
            <StatusBadge label={file.parse_status} tone={file.parse_status === "success" ? "success" : "neutral"} />
            {file.language ? <StatusBadge label={file.language} tone="accent" /> : null}
            {file.parser_version ? <StatusBadge label={file.parser_version} tone="neutral" /> : null}
          </div>
        </div>
        <button type="button" onClick={onClose} className="rounded p-1 text-muted hover:bg-hover hover:text-fg" aria-label="Close inspector">
          <X size={14} />
        </button>
      </div>
      <nav className="flex gap-1 border-b border-border px-2 py-2" aria-label="File intelligence">
        {TABS.map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setTab(item)}
            className={`rounded-[6px] px-2 py-1 text-[11px] ${tab === item ? "bg-elevated text-fg" : "text-fg-subtle hover:bg-hover"}`}
          >
            {item}
          </button>
        ))}
      </nav>
      <div className="min-h-0 flex-1 overflow-auto p-3 text-[11px]">
        {activeQuery.isLoading ? <p className="text-muted">Loading…</p> : null}
        {activeQuery.isError ? <p className="text-error">Could not load analysis data.</p> : null}
        {tab === "symbols" ? <SymbolList rows={symbols.data ?? []} /> : null}
        {tab === "imports" ? <ImportList rows={imports.data ?? []} /> : null}
        {tab === "dependencies" ? <EdgeList rows={dependencies.data ?? []} direction="outgoing" /> : null}
        {tab === "dependents" ? <EdgeList rows={dependents.data ?? []} direction="incoming" /> : null}
      </div>
    </aside>
  );
}

function SymbolList({ rows }: { rows: SymbolOut[] }) {
  if (!rows.length) return <p className="text-muted">No symbols extracted.</p>;
  return (
    <ul className="space-y-1">
      {rows.map((symbol) => (
        <li key={symbol.id} className="flex items-center justify-between gap-2 border-b border-border py-1 last:border-0">
          <span className="truncate font-mono text-fg-subtle" title={symbol.qualified_name}>{symbol.qualified_name}</span>
          <span className="shrink-0 font-mono text-[10px] text-muted">{symbol.symbol_type} · L{symbol.start_line}</span>
        </li>
      ))}
    </ul>
  );
}

function ImportList({ rows }: { rows: ImportOut[] }) {
  if (!rows.length) return <p className="text-muted">No imports found.</p>;
  return (
    <ul className="space-y-2">
      {rows.map((row) => (
        <li key={row.id} className="border-b border-border py-1 last:border-0">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate font-mono text-fg-subtle">{row.raw_specifier}</span>
            <StatusBadge label={row.resolution_status} tone={row.resolution_status === "resolved_local" ? "success" : "warning"} />
          </div>
          <div className="mt-0.5 truncate font-mono text-[10px] text-muted">L{row.line}: {row.evidence_text}</div>
          {row.declared_in ? <div className="truncate font-mono text-[10px] text-muted">declared in {row.declared_in}</div> : null}
        </li>
      ))}
    </ul>
  );
}

function EdgeList({ rows, direction }: { rows: DependencyOut[]; direction: "outgoing" | "incoming" }) {
  if (!rows.length) return <p className="text-muted">No {direction} edges.</p>;
  return (
    <ul className="space-y-2">
      {rows.map((row) => (
        <li key={row.id} className="border-b border-border py-1 last:border-0">
          <div className="truncate font-mono text-fg-subtle">{direction === "outgoing" ? row.target_path : row.source_path}</div>
          <div className="truncate font-mono text-[10px] text-muted">L{row.line}: {row.evidence_text}</div>
        </li>
      ))}
    </ul>
  );
}
