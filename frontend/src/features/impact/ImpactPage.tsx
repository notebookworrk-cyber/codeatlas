import { useMutation, useQuery } from "@tanstack/react-query";
import { Play, ShieldAlert } from "lucide-react";
import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { ArchitectureCanvas } from "@/features/architecture/ArchitectureCanvas";
import { apiGet, apiPost } from "@/services/api";
import type { ArchitectureGraph } from "@/types/architecture";
import type { FileOut } from "@/types/file";
import type { ImpactItem, ImpactReport } from "@/types/impact";
import { ReactFlowProvider } from "@xyflow/react";

export function ImpactPage() {
  const { repoId = "" } = useParams();
  const [selected, setSelected] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [depth, setDepth] = useState(3);

  const filesQuery = useQuery({
    queryKey: ["impact-files", repoId, search],
    queryFn: () => apiGet<{ items: FileOut[] }>(
      `/api/repositories/${repoId}/files?page_size=500&source_only=true${search ? `&search=${encodeURIComponent(search)}` : ""}`,
    ),
    enabled: Boolean(repoId),
  });

  const mutation = useMutation({
    mutationFn: () => apiPost<ImpactReport>(`/api/repositories/${repoId}/impact`, { file_ids: selected, depth }),
  });
  const report = mutation.data;

  const highlight = useMemo(() => {
    const map: Record<string, string> = {};
    if (!report) return map;
    report.direct.forEach((i) => { map[i.path] = "direct"; });
    report.indirect.forEach((i) => { map[i.path] = "indirect"; });
    report.related.forEach((i) => { map[i.path] = "related"; });
    report.targets.forEach((i) => { map[i.path] = "target"; });
    return map;
  }, [report]);

  const graphQuery = useQuery({
    queryKey: ["impact-graph", repoId, report?.targets[0]?.path, depth],
    queryFn: () => {
      const params = new URLSearchParams({
        granularity: "file", depth: String(depth), direction: "both", limit: "300",
      });
      if (report?.targets[0]?.path) params.set("focus", report.targets[0].path);
      return apiGet<ArchitectureGraph>(`/api/repositories/${repoId}/architecture?${params.toString()}`);
    },
    enabled: Boolean(report && report.targets.length),
  });
  const onSelect = useMemo(() => () => undefined, []);

  function toggle(id: string) {
    setSelected((prev) => prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]);
  }

  return (
    <div>
      <PageHeader
        title="Impact Analysis"
        description="Potential dependents of a change. A module is listed because it imports the selected file; static analysis cannot guarantee runtime behavior."
      />
      <div className="flex min-h-[calc(100vh-140px)]">
        <aside className="w-[300px] shrink-0 border-r border-border bg-sidebar p-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-muted">Selected files ({selected.length})</div>
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter source files…"
            className="mt-2 h-8 w-full rounded-[7px] border border-border bg-bg px-2 font-mono text-[11px] text-fg placeholder:text-muted focus:border-accent"
          />
          <ul className="mt-2 max-h-64 overflow-auto">
            {filesQuery.data?.items.map((f) => (
              <li key={f.id}>
                <label className="flex cursor-pointer items-center gap-2 rounded-[6px] px-1 py-1 text-[11px] hover:bg-hover">
                  <input type="checkbox" checked={selected.includes(f.id)} onChange={() => toggle(f.id)} />
                  <span className="truncate font-mono text-fg-subtle">{f.relative_path}</span>
                </label>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex items-center gap-2 text-[11px] text-fg-subtle">
            <span>Depth</span>
            <input type="range" min={1} max={8} value={depth} onChange={(e) => setDepth(Number(e.target.value))} className="flex-1" />
            <span className="tabular font-mono">{depth}</span>
          </div>
          <button
            type="button"
            onClick={() => mutation.mutate()}
            disabled={!selected.length || mutation.isPending}
            className="mt-3 inline-flex h-9 w-full items-center justify-center gap-2 rounded-[8px] bg-accent text-[12px] font-medium text-on-accent hover:opacity-90 disabled:opacity-50"
          >
            {mutation.isPending ? "Analyzing…" : <><Play size={14} aria-hidden="true" /> Analyze Change Impact</>}
          </button>
          {mutation.isError ? <p className="mt-2 text-[11px] text-error">{mutation.error.message}</p> : null}
        </aside>

        <section className="min-w-0 flex-1 overflow-auto p-4">
          {!report ? (
            <p className="text-[12px] text-muted">Select one or more files, then analyze their impact.</p>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge label={`${report.direct.length} direct`} tone="accent" />
                <StatusBadge label={`${report.indirect.length} indirect`} tone="warning" />
                <StatusBadge label={`${report.related.length} related`} tone="success" />
                <StatusBadge label={`${report.unresolved.length} unresolved`} tone="muted" />
                {report.truncated ? <StatusBadge label="truncated" tone="warning" /> : null}
              </div>

              {graphQuery.data ? (
                <div className="h-[380px] overflow-hidden rounded-[9px] border border-border">
                  <ReactFlowProvider>
                    <ArchitectureCanvas graph={graphQuery.data} layout="focused" onSelect={onSelect} fitToken={0} highlight={highlight} />
                  </ReactFlowProvider>
                </div>
              ) : null}

              <div className="grid gap-3 lg:grid-cols-2">
                <ReportGroup title="Direct dependents" items={report.direct} />
                <ReportGroup title="Indirect dependents" items={report.indirect} />
                <ReportGroup title="Related (cycle members)" items={report.related} />
              </div>

              {report.cycles.length ? (
                <section className="rounded-[8px] border border-border bg-surface p-3">
                  <h3 className="text-[12px] font-semibold text-fg">Related circular dependency groups</h3>
                  {report.cycles.map((c, i) => <div key={i} className="mt-2 flex flex-wrap gap-1.5">{c.members.map((m) => <StatusBadge key={m} label={m} tone="warning" />)}</div>)}
                </section>
              ) : null}

              {report.unresolved.length ? (
                <section className="rounded-[8px] border border-border bg-surface p-3">
                  <h3 className="text-[12px] font-semibold text-fg">Unresolved imports that may limit this analysis</h3>
                  {report.unresolved.slice(0, 20).map((u, i) => (
                    <div key={i} className="mt-1 font-mono text-[11px] text-fg-subtle">{u.path} → {u.raw_specifier} <span className="text-muted">({u.resolution_status})</span></div>
                  ))}
                </section>
              ) : null}

              <section className="rounded-[8px] border border-warning/30 bg-warning/5 p-3">
                <div className="flex items-center gap-2 text-[12px] font-semibold text-warning"><ShieldAlert size={14} /> Static analysis limitations</div>
                <ul className="mt-2 list-disc pl-5 text-[11px] text-fg-subtle">
                  {report.limitations.map((l, i) => <li key={i}>{l}</li>)}
                </ul>
              </section>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function ReportGroup({ title, items }: { title: string; items: ImpactItem[] }) {
  return (
    <section className="rounded-[8px] border border-border bg-surface">
      <div className="border-b border-border px-3 py-2 text-[11px] font-medium text-fg">{title} <span className="text-muted">({items.length})</span></div>
      <div className="max-h-72 overflow-auto">
        {items.length === 0 ? <div className="p-3 text-[11px] text-muted">None.</div> : null}
        {items.map((i) => (
          <div key={i.file_id + i.level} className="border-b border-border px-3 py-2 last:border-0">
            <div className="flex items-center justify-between gap-2">
              <span className="truncate font-mono text-[11px] text-fg">{i.path}</span>
              <span className="shrink-0 font-mono text-[10px] text-muted">{i.distance ? `depth ${i.distance}` : i.level}</span>
            </div>
            <div className="mt-0.5 text-[10px] text-fg-subtle">{i.reason}</div>
            {i.evidence_text ? <div className="truncate font-mono text-[10px] text-muted">L{i.evidence_line}: {i.evidence_text}</div> : null}
            {i.paths[0] ? <div className="mt-0.5 truncate font-mono text-[10px] text-muted">path: {i.paths[0].join(" ← ")}</div> : null}
          </div>
        ))}
      </div>
    </section>
  );
}
