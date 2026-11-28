import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { apiGet } from "@/services/api";
import type { CycleGroup, DependencyOut, ImportOut, SymbolOut } from "@/types/analysis";
import type { FileOut } from "@/types/file";

type Tab = "outgoing" | "incoming" | "external" | "unresolved" | "cycles";

export function DependenciesPage() {
  const { repoId = "" } = useParams();
  const [selectedId, setSelectedId] = useState("");
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState<Tab>("outgoing");

  const filesQuery = useQuery({
    queryKey: ["files-all", repoId, search],
    queryFn: () => apiGet<{ items: FileOut[] }>(
      `/api/repositories/${repoId}/files?page_size=500${search ? `&search=${encodeURIComponent(search)}` : ""}`,
    ),
    enabled: Boolean(repoId),
  });

  const files = filesQuery.data?.items ?? [];
  const selected = files.find((f) => f.id === selectedId) ?? null;

  const outgoing = useQuery({
    queryKey: ["deps-out", repoId, selectedId],
    queryFn: () => apiGet<DependencyOut[]>(`/api/repositories/${repoId}/dependencies?file_id=${selectedId}&direction=outgoing&limit=1000`),
    enabled: Boolean(selectedId) && tab === "outgoing",
  });
  const incoming = useQuery({
    queryKey: ["deps-in", repoId, selectedId],
    queryFn: () => apiGet<DependencyOut[]>(`/api/repositories/${repoId}/dependencies?file_id=${selectedId}&direction=incoming&limit=1000`),
    enabled: Boolean(selectedId) && tab === "incoming",
  });
  const imports = useQuery({
    queryKey: ["imports", repoId, selectedId],
    queryFn: () => apiGet<ImportOut[]>(`/api/repositories/${repoId}/imports?file_id=${selectedId}&limit=1000`),
    enabled: Boolean(selectedId),
  });
  const cycles = useQuery({
    queryKey: ["cycles", repoId],
    queryFn: () => apiGet<CycleGroup[]>(`/api/repositories/${repoId}/cycles`),
    enabled: Boolean(repoId) && tab === "cycles",
  });

  const external = useMemo(
    () => (imports.data ?? []).filter((i) => ["external", "external_declared", "builtin", "standard_library"].includes(i.resolution_status)),
    [imports.data],
  );
  const unresolved = useMemo(
    () => (imports.data ?? []).filter((i) => ["unresolved", "ambiguous", "dynamic_unresolved", "unsupported"].includes(i.resolution_status)),
    [imports.data],
  );

  const edges = tab === "outgoing" ? outgoing.data ?? [] : incoming.data ?? [];

  return (
    <div>
      <PageHeader title="Dependencies" description="Incoming and outgoing dependencies with source evidence, external packages, unresolved imports and cycles." />
      <div className="flex min-h-[calc(100vh-140px)]">
        <aside className="w-[280px] shrink-0 border-r border-border bg-sidebar p-2">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter files…"
            className="mb-2 h-8 w-full rounded-[7px] border border-border bg-bg px-2 font-mono text-[11px] text-fg placeholder:text-muted focus:border-accent"
          />
          <ul className="max-h-[calc(100vh-220px)] overflow-auto">
            {files.map((f) => (
              <li key={f.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(f.id)}
                  className={`flex w-full items-center justify-between gap-2 rounded-[6px] px-2 py-1.5 text-left text-[11px] ${f.id === selectedId ? "bg-elevated text-fg" : "text-fg-subtle hover:bg-hover hover:text-fg"}`}
                >
                  <span className="truncate font-mono">{f.relative_path}</span>
                  <span className="shrink-0 font-mono text-[9px] text-muted">{f.language}</span>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        <section className="min-w-0 flex-1 p-4">
          {!selected ? (
            <p className="text-[12px] text-muted">Select a file to inspect its dependencies.</p>
          ) : (
            <>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="font-mono text-[13px] text-fg">{selected.relative_path}</div>
                <nav className="flex gap-1" aria-label="Dependency views">
                  {(["outgoing", "incoming", "external", "unresolved", "cycles"] as Tab[]).map((t) => (
                    <button key={t} type="button" onClick={() => setTab(t)} className={`rounded-[6px] px-2.5 py-1 text-[11px] ${tab === t ? "bg-elevated text-fg" : "text-fg-subtle hover:bg-hover"}`}>
                      {t}
                    </button>
                  ))}
                </nav>
              </div>

              {(tab === "outgoing" || tab === "incoming") ? (
                <EdgeTable edges={edges} direction={tab} />
              ) : null}
              {tab === "external" ? (
                <ImportTable rows={external} title="External packages and builtins" />
              ) : null}
              {tab === "unresolved" ? (
                <ImportTable rows={unresolved} title="Unresolved imports — never drawn as graph edges" />
              ) : null}
              {tab === "cycles" ? (
                <div className="space-y-2">
                  {cycles.isLoading ? <p className="text-[12px] text-muted">Loading…</p> : null}
                  {cycles.isError ? <p className="text-[12px] text-error">Could not load cycle data.</p> : null}
                  {(cycles.data ?? []).length === 0 && !cycles.isLoading ? <p className="text-[12px] text-muted">No circular dependency groups detected.</p> : null}
                  {cycles.data?.map((c, i) => (
                    <div key={i} className="rounded-[8px] border border-border bg-surface p-3">
                      <div className="flex items-center gap-2">
                        <StatusBadge label={`${c.size} modules`} tone="warning" />
                        <StatusBadge label={`${c.edge_count} internal edges`} tone="neutral" />
                        <span className="text-[10px] text-muted">{c.explanation}</span>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">{c.members.map((m) => <StatusBadge key={m} label={m} tone="neutral" />)}</div>
                    </div>
                  ))}
                </div>
              ) : null}
              {(tab === "outgoing" || tab === "incoming") && (tab === "outgoing" ? outgoing.isError : incoming.isError) ? (
                <p className="text-[12px] text-error">Could not load dependency edges.</p>
              ) : null}
            </>
          )}
        </section>
      </div>
    </div>
  );
}

function EdgeTable({ edges, direction }: { edges: DependencyOut[]; direction: string }) {
  return (
    <div className="overflow-hidden rounded-[8px] border border-border">
      <div className="border-b border-border bg-surface px-3 py-2 text-[11px] text-muted">
        {direction === "outgoing" ? "This file imports" : "Files that import this file"} · {edges.length} edges
      </div>
      {edges.length === 0 ? <div className="p-3 text-[12px] text-muted">No edges.</div> : null}
      {edges.map((e) => (
        <div key={e.id} className="border-b border-border px-3 py-2 last:border-0">
          <div className="flex items-center justify-between gap-3">
            <span className="truncate font-mono text-[12px] text-fg-subtle">
              {direction === "outgoing" ? e.target_path : e.source_path}
            </span>
            <div className="flex shrink-0 items-center gap-2">
              <span className="font-mono text-[10px] text-muted">L{e.line}</span>
              <StatusBadge label={e.confidence} tone={e.confidence === "confirmed" ? "success" : "warning"} />
            </div>
          </div>
          <div className="mt-0.5 truncate font-mono text-[10px] text-muted">{e.evidence_text}</div>
        </div>
      ))}
    </div>
  );
}

function ImportTable({ rows, title }: { rows: ImportOut[]; title: string }) {
  return (
    <div className="overflow-hidden rounded-[8px] border border-border">
      <div className="border-b border-border bg-surface px-3 py-2 text-[11px] text-muted">{title} · {rows.length}</div>
      {rows.length === 0 ? <div className="p-3 text-[12px] text-muted">None.</div> : null}
      {rows.map((i) => (
        <div key={i.id} className="border-b border-border px-3 py-2 last:border-0">
          <div className="flex items-center justify-between gap-3">
            <span className="truncate font-mono text-[12px] text-fg-subtle">{i.raw_specifier}</span>
            <StatusBadge label={i.resolution_status} tone={["external", "external_declared", "builtin", "standard_library"].includes(i.resolution_status) ? "neutral" : "warning"} />
          </div>
          <div className="mt-0.5 truncate font-mono text-[10px] text-muted">L{i.line}: {i.evidence_text}</div>
        </div>
      ))}
    </div>
  );
}

// Keep SymbolOut referenced for future inspector integration.
export type { SymbolOut };
