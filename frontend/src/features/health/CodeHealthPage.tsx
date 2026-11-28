import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { apiGet } from "@/services/api";
import type { HealthFinding, HealthReport } from "@/types/health";

const GROUPS: { type: string; title: string; tone: "success" | "warning" | "accent" | "neutral" | "error" }[] = [
  { type: "dependency_hotspot", title: "Dependency hotspots", tone: "accent" },
  { type: "large_file", title: "Large files", tone: "warning" },
  { type: "large_function", title: "Large functions", tone: "warning" },
  { type: "complex_function", title: "Complex functions", tone: "warning" },
  { type: "circular_dependency", title: "Circular dependencies", tone: "error" },
  { type: "unresolved_import", title: "Unresolved imports", tone: "neutral" },
];

export function CodeHealthPage() {
  const { repoId = "" } = useParams();
  const query = useQuery({
    queryKey: ["code-health", repoId],
    queryFn: () => apiGet<HealthReport>(`/api/repositories/${repoId}/code-health`),
    enabled: Boolean(repoId),
  });

  const report = query.data;
  return (
    <div>
      <PageHeader title="Code Health" description="Measurements and observations. Thresholds are descriptive, not grades; no overall health score is produced." />
      {query.isLoading ? <p className="p-4 text-[12px] text-muted">Loading…</p> : null}
      {query.isError ? <p className="p-4 text-[12px] text-error">{query.error.message}</p> : null}
      {report ? (
        <div className="space-y-4 px-6 py-5">
          <section className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
            <Metric label="Files" value={report.summary.file_count} />
            <Metric label="Source files" value={report.summary.source_file_count} />
            <Metric label="Lines of code" value={report.summary.total_loc} />
            <Metric label="Functions" value={report.summary.function_count} />
            <Metric label="Classes" value={report.summary.class_count} />
            <Metric label="Avg function length" value={report.summary.average_function_length} />
            <Metric label="Imports" value={report.summary.import_count} />
            <Metric label="Local edges" value={report.summary.dependency_count} />
            <Metric label="Unresolved" value={report.summary.unresolved_imports} />
            <Metric label="Cycles" value={report.summary.cycle_count} />
            <Metric label="Large files" value={report.summary.large_files} />
            <Metric label="Complex functions" value={report.summary.complex_functions} />
          </section>

          <section className="rounded-[10px] border border-border bg-surface p-4">
            <h2 className="text-[13px] font-semibold text-fg">Language distribution</h2>
            <div className="mt-3 space-y-2">
              {report.languages.map((l) => {
                const pct = report.summary.file_count ? Math.round((l.files / report.summary.file_count) * 100) : 0;
                return (
                  <div key={l.language} className="flex items-center gap-3 text-[11px]">
                    <span className="w-24 shrink-0 font-mono text-fg-subtle">{l.language}</span>
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-elevated"><div className="h-full bg-accent" style={{ width: `${pct}%` }} /></div>
                    <span className="w-16 shrink-0 text-right tabular font-mono text-muted">{l.files} · {pct}%</span>
                  </div>
                );
              })}
            </div>
          </section>

          <div className="grid gap-3 lg:grid-cols-2">
            {GROUPS.map((group) => {
              const items = group.type === "dependency_hotspot"
                ? report.hotspots
                : report.findings.filter((f) => f.type === group.type);
              return (
                <section key={group.type} className="rounded-[10px] border border-border bg-surface">
                  <div className="flex items-center justify-between border-b border-border px-3 py-2">
                    <h2 className="text-[12px] font-semibold text-fg">{group.title}</h2>
                    <StatusBadge label={String(items.length)} tone={group.tone} />
                  </div>
                  <div className="max-h-64 overflow-auto">
                    {items.length === 0 ? <p className="p-3 text-[11px] text-muted">No findings.</p> : null}
                    {items.map((item, i) => <FindingRow key={`${item.path}-${item.line ?? i}`} item={item} repoId={repoId} />)}
                  </div>
                </section>
              );
            })}
          </div>

          {report.truncated ? <p className="text-[11px] text-warning">Findings were truncated; increase scope or use the API for full lists.</p> : null}

          <section className="rounded-[10px] border border-border bg-surface p-4">
            <h2 className="text-[13px] font-semibold text-fg">Methodology</h2>
            <ul className="mt-2 list-disc pl-5 text-[11px] text-fg-subtle">
              {report.methodology.map((m, i) => <li key={i}>{m}</li>)}
            </ul>
            <p className="mt-3 text-[11px] text-muted">Full details: docs/analysis-methodology.md</p>
          </section>
        </div>
      ) : null}
    </div>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-[9px] border border-border bg-surface p-3">
      <div className="text-[10px] text-muted">{label}</div>
      <div className="mt-1 tabular font-mono text-[17px] font-semibold text-fg">{value}</div>
    </div>
  );
}

function FindingRow({ item, repoId }: { item: HealthFinding; repoId: string }) {
  return (
    <div className="border-b border-border px-3 py-2 last:border-0">
      <div className="flex items-center justify-between gap-2">
        {item.file_id ? (
          <Link to={`/repo/${repoId}/explorer?file=${encodeURIComponent(item.path)}`} className="truncate font-mono text-[11px] text-accent hover:underline">
            {item.path}{item.line ? `:${item.line}` : ""}
          </Link>
        ) : (
          <span className="truncate font-mono text-[11px] text-fg-subtle">{item.path}</span>
        )}
        {item.value !== null ? <span className="shrink-0 tabular font-mono text-[10px] text-muted">{item.value}</span> : null}
      </div>
      <div className="mt-0.5 text-[10px] text-fg-subtle">{item.message}</div>
      {item.evidence ? <div className="truncate font-mono text-[10px] text-muted">{item.evidence}</div> : null}
    </div>
  );
}
