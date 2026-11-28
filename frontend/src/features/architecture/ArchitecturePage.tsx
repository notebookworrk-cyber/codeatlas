import { useQuery } from "@tanstack/react-query";
import { Crosshair, Maximize2, RotateCcw } from "lucide-react";
import { ReactFlowProvider } from "@xyflow/react";
import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import { GraphLegend } from "@/components/GraphLegend";
import { InspectorPanel } from "@/components/InspectorPanel";
import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { ArchitectureCanvas } from "@/features/architecture/ArchitectureCanvas";
import { apiGet } from "@/services/api";
import type { ArchitectureGraph, GraphNode, LayoutKind } from "@/types/architecture";

type ViewState = {
  granularity: "file" | "directory";
  depth: number;
  direction: "both" | "incoming" | "outgoing";
  includeExternal: boolean;
  layout: LayoutKind;
  focus: string;
};

const DEFAULT_VIEW: ViewState = {
  granularity: "directory",
  depth: 1,
  direction: "both",
  includeExternal: false,
  layout: "hierarchical",
  focus: "",
};

function loadView(repoId: string): ViewState {
  try {
    const raw = localStorage.getItem(`codeatlas.graph.${repoId}`);
    if (raw) return { ...DEFAULT_VIEW, ...(JSON.parse(raw) as Partial<ViewState>) };
  } catch {
    /* ignore */
  }
  return DEFAULT_VIEW;
}

export function ArchitecturePage() {
  const { repoId = "" } = useParams();
  const [view, setView] = useState<ViewState>(() => loadView(repoId));
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [focusInput, setFocusInput] = useState(view.focus);
  const [fitToken, setFitToken] = useState(0);

  useEffect(() => {
    localStorage.setItem(`codeatlas.graph.${repoId}`, JSON.stringify(view));
  }, [repoId, view]);

  const query = useQuery({
    queryKey: ["architecture", repoId, view],
    queryFn: () => {
      const params = new URLSearchParams({
        granularity: view.granularity,
        depth: String(view.depth),
        direction: view.direction,
        include_external: String(view.includeExternal),
        limit: "300",
      });
      if (view.focus.trim()) params.set("focus", view.focus.trim());
      return apiGet<ArchitectureGraph>(`/api/repositories/${repoId}/architecture?${params.toString()}`);
    },
    enabled: Boolean(repoId),
  });

  const onSelect = useCallback((node: GraphNode | null) => setSelected(node), []);
  const graph = query.data;

  function patch(next: Partial<ViewState>) {
    setView((v) => ({ ...v, ...next }));
  }

  function applyFocus() {
    patch({ focus: focusInput.trim() });
  }

  function reset() {
    setFocusInput("");
    setView(DEFAULT_VIEW);
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageHeader
        title="Architecture"
        description="Repository architecture map. Every edge comes from stored source evidence; unresolved imports are never drawn as edges."
        actions={
          <>
            <button type="button" onClick={() => setFitToken((t) => t + 1)} className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle hover:bg-hover hover:text-fg">
              <Maximize2 size={13} aria-hidden="true" /> Fit view
            </button>
            <button type="button" onClick={reset} className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle hover:bg-hover hover:text-fg">
              <RotateCcw size={13} aria-hidden="true" /> Reset
            </button>
          </>
        }
      />

      <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-2 text-[11px]">
        <Select label="Level" value={view.granularity} onChange={(v) => patch({ granularity: v as ViewState["granularity"] })} options={[["directory", "Directories"], ["file", "Files"]]} />
        <Select label="Layout" value={view.layout} onChange={(v) => patch({ layout: v as LayoutKind })} options={[["hierarchical", "Hierarchical"], ["force", "Force-directed"], ["grouped", "Grouped by directory"], ["focused", "Dependency-focused"]]} />
        <Select label="Depth" value={String(view.depth)} onChange={(v) => patch({ depth: Number(v) })} options={[["0", "0"], ["1", "1"], ["2", "2"], ["3", "3"]]} />
        <Select label="Direction" value={view.direction} onChange={(v) => patch({ direction: v as ViewState["direction"] })} options={[["both", "Both"], ["incoming", "Incoming"], ["outgoing", "Outgoing"]]} />
        <label className="flex items-center gap-1.5 text-fg-subtle">
          <input type="checkbox" checked={view.includeExternal} onChange={(e) => patch({ includeExternal: e.target.checked })} />
          External packages
        </label>
        <div className="flex items-center gap-1">
          <input
            value={focusInput}
            onChange={(e) => setFocusInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") applyFocus(); }}
            placeholder="Focus path or file…"
            aria-label="Focus graph on a path"
            className="h-7 w-48 rounded-[6px] border border-border bg-bg px-2 font-mono text-[11px] text-fg placeholder:text-muted focus:border-accent"
          />
          <button type="button" onClick={applyFocus} className="inline-flex h-7 w-7 items-center justify-center rounded-[6px] border border-border bg-surface text-fg-subtle hover:bg-hover hover:text-fg" aria-label="Apply focus">
            <Crosshair size={13} />
          </button>
        </div>
        {graph?.meta.truncated ? <StatusBadge label="scoped view" tone="warning" /> : null}
        {query.isFetching ? <StatusBadge label="updating" tone="accent" /> : null}
      </div>

      {query.isError ? (
        <div className="p-4 text-[12px] text-error">Could not load architecture: {query.error.message}</div>
      ) : null}
      {query.isLoading || !graph ? (
        <div className="p-4 text-[12px] text-muted">Loading architecture…</div>
      ) : (
        <div className="flex min-h-0 flex-1">
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            <ReactFlowProvider>
              <ArchitectureCanvas graph={graph} layout={view.layout} onSelect={onSelect} fitToken={fitToken} />
            </ReactFlowProvider>
            <div className="flex items-center justify-between border-t border-border bg-sidebar px-4 py-2">
              <GraphLegend truncated={graph.meta.truncated} shown={graph.meta.returned_nodes} total={graph.meta.total_nodes} />
            </div>
            <div className="max-h-16 overflow-auto border-t border-border bg-sidebar px-4 py-1.5 text-[10px] text-muted">
              {graph.meta.limitations.map((l, i) => <div key={i}>· {l}</div>)}
            </div>
          </div>
          <InspectorPanel repositoryId={repoId} node={selected} onClose={() => onSelect(null)} />
        </div>
      )}
    </div>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: [string, string][];
}) {
  return (
    <label className="flex items-center gap-1.5 text-muted">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-7 rounded-[6px] border border-border bg-surface px-1.5 text-[11px] text-fg-subtle focus:border-accent"
      >
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </label>
  );
}
