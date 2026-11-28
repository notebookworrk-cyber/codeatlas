import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import type { ReactNode } from "react";

import { StatusBadge } from "@/components/StatusBadge";
import { apiGet } from "@/services/api";
import type { GraphNode } from "@/types/architecture";
import type { DependencyOut, ImportOut, SymbolOut } from "@/types/analysis";

export function InspectorPanel({
  repositoryId,
  node,
  onClose,
}: {
  repositoryId: string;
  node: GraphNode | null;
  onClose: () => void;
}) {
  const enabled = Boolean(node && node.kind === "file" && node.file_id);
  const fileId = node?.file_id ?? "";

  const symbols = useQuery({
    queryKey: ["symbols", repositoryId, fileId],
    queryFn: () => apiGet<SymbolOut[]>(`/api/repositories/${repositoryId}/symbols?file_id=${fileId}`),
    enabled,
  });
  const deps = useQuery({
    queryKey: ["deps", repositoryId, fileId],
    queryFn: () => apiGet<DependencyOut[]>(`/api/repositories/${repositoryId}/dependencies?file_id=${fileId}&direction=both&limit=200`),
    enabled,
  });
  const imports = useQuery({
    queryKey: ["imports-unresolved", repositoryId, fileId],
    queryFn: () => apiGet<ImportOut[]>(`/api/repositories/${repositoryId}/imports?file_id=${fileId}&limit=200`),
    enabled,
  });

  if (!node) {
    return (
      <aside className="w-[320px] shrink-0 border-l border-border bg-sidebar p-4 text-[12px] text-muted">
        Select a node to inspect its symbols, dependencies and evidence.
      </aside>
    );
  }

  return (
    <aside className="flex w-[340px] shrink-0 flex-col border-l border-border bg-sidebar">
      <div className="flex items-start justify-between gap-2 border-b border-border p-3">
        <div className="min-w-0">
          <div className="truncate font-mono text-[13px] font-semibold text-fg">{node.label}</div>
          <div className="break-all font-mono text-[10px] text-muted">{node.path || "root"}</div>
          <div className="mt-2 flex flex-wrap gap-1">
            <StatusBadge label={node.kind} tone="accent" />
            {node.language ? <StatusBadge label={node.language} tone="neutral" /> : null}
            {node.parse_status ? <StatusBadge label={node.parse_status} tone={node.parse_status === "success" || node.parse_status === "partial" ? "success" : "muted"} /> : null}
          </div>
        </div>
        <button type="button" onClick={onClose} className="rounded p-1 text-muted hover:bg-hover hover:text-fg" aria-label="Close inspector">
          <X size={14} />
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-auto p-3 text-[11px]">
        {!enabled ? (
          <p className="text-muted">Directory/external node. Drill into a file node to inspect source evidence.</p>
        ) : (
          <>
            <Section title={`Symbols (${symbols.data?.length ?? 0})`}>
              {symbols.data?.slice(0, 40).map((s) => (
                <Row key={s.id} left={s.name} right={s.symbol_type} />
              ))}
              {symbols.data?.length === 0 ? <p className="text-muted">No symbols extracted.</p> : null}
            </Section>

            <Section title={`Dependency edges (${deps.data?.length ?? 0})`}>
              {deps.data?.slice(0, 40).map((d) => (
                <div key={d.id} className="border-b border-border py-1.5 last:border-0">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-mono text-fg-subtle">{d.source_path} → {d.target_path}</span>
                    <StatusBadge label={d.confidence} tone={d.confidence === "confirmed" ? "success" : "warning"} />
                  </div>
                  <div className="mt-0.5 truncate font-mono text-[10px] text-muted">L{d.line}: {d.evidence_text}</div>
                </div>
              ))}
            </Section>

            <Section title={`Imports (${imports.data?.length ?? 0})`}>
              {imports.data?.slice(0, 40).map((i) => (
                <div key={i.id} className="border-b border-border py-1.5 last:border-0">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-mono text-fg-subtle">{i.raw_specifier}</span>
                    <StatusBadge
                      label={i.resolution_status}
                      tone={i.resolution_status === "resolved_local" ? "success" : i.resolution_status === "external" ? "neutral" : "warning"}
                    />
                  </div>
                  <div className="truncate font-mono text-[10px] text-muted">L{i.line}: {i.evidence_text}</div>
                </div>
              ))}
            </Section>
          </>
        )}
      </div>
    </aside>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mb-4">
      <h3 className="mb-1.5 text-[10px] font-medium uppercase tracking-wider text-muted">{title}</h3>
      {children}
    </section>
  );
}

function Row({ left, right }: { left: string; right: string }) {
  return (
    <div className="flex items-center justify-between gap-2 border-b border-border py-1 last:border-0">
      <span className="truncate font-mono text-fg-subtle">{left}</span>
      <span className="shrink-0 font-mono text-[10px] text-muted">{right}</span>
    </div>
  );
}
