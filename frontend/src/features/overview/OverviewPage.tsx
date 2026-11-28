import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { Loader2, RefreshCw, Square } from "lucide-react";

import { AnalysisPanel } from "@/components/AnalysisPanel";
import { EmptyState } from "@/components/EmptyState";
import { PageHeader } from "@/components/PageHeader";
import { ScanProgress } from "@/components/ScanProgress";
import { StatusBadge } from "@/components/StatusBadge";
import { apiGet, apiPost } from "@/services/api";
import { useRepositoryStore } from "@/stores/repositoryStore";
import type { Repository, ScanStatus } from "@/types/repository";

export function OverviewPage() {
  const { repoId } = useParams();
  const current = useRepositoryStore((s) => s.currentRepository);
  const id = repoId ?? current?.id ?? "";

  const repoQuery = useQuery({
    queryKey: ["repository", id],
    queryFn: () => apiGet<Repository>(`/api/repositories/${id}`),
    enabled: Boolean(id),
  });

  const scanQuery = useQuery({
    queryKey: ["scan-status", id],
    queryFn: () => apiGet<ScanStatus>(`/api/repositories/${id}/scan-status`),
    enabled: Boolean(id),
    refetchInterval: (query) =>
      query.state.data?.status === "running" || query.state.data?.status === "queued" ? 1000 : false,
  });

  const repo = repoQuery.data;
  const scanning = scanQuery.data?.status === "running" || scanQuery.data?.status === "queued";

  async function refresh() {
    await apiPost(`/api/repositories/${id}/scan`, { mode: "incremental" });
    await scanQuery.refetch();
  }

  async function cancel() {
    await apiPost(`/api/repositories/${id}/cancel-scan`, {});
    await scanQuery.refetch();
  }

  if (!id) {
    return (
      <div>
        <PageHeader title="Overview" description="Project summary for the open repository." />
        <EmptyState title="No repository indexed" description="Open a repository to see its overview." />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title={repo?.name ?? "Overview"}
        description="Repository overview. Static analysis is evidence-based; unresolved items are reported, not hidden."
        actions={
          <>
            <button type="button" onClick={refresh} disabled={scanning} className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle hover:bg-hover hover:text-fg disabled:opacity-50">
              {scanning ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <RefreshCw size={13} aria-hidden="true" />}
              Refresh index
            </button>
            {scanning ? (
              <button type="button" onClick={cancel} className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle hover:bg-hover hover:text-fg">
                <Square size={13} aria-hidden="true" /> Cancel
              </button>
            ) : null}
          </>
        }
      />

      <div className="space-y-4 px-6 py-5">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Metric label="State" value={repo?.index_state ?? "—"} />
          <Metric label="Files indexed" value={String((scanQuery.data?.stats.scanned_files as number | undefined) ?? "—")} />
          <Metric label="Source files" value={String((scanQuery.data?.stats.source_files as number | undefined) ?? "—")} />
          <Metric label="Skipped / errors" value={`${(scanQuery.data?.stats.skipped as number | undefined) ?? 0} / ${(scanQuery.data?.stats.errors as number | undefined) ?? 0}`} />
        </div>

        <div className="max-w-md">
          <ScanProgress status={scanQuery.data} />
        </div>

        {repo ? (
          <section className="max-w-3xl rounded-[10px] border border-border bg-surface p-4">
            <h2 className="text-[13px] font-semibold text-fg">Repository</h2>
            <dl className="mt-2 grid grid-cols-[120px_1fr] gap-y-1.5 text-[12px]">
              <dt className="text-muted">Path</dt><dd className="truncate font-mono text-fg-subtle">{repo.root_path}</dd>
              <dt className="text-muted">Last indexed</dt><dd className="text-fg-subtle">{repo.last_indexed_at ?? "never"}</dd>
              <dt className="text-muted">Gitignore</dt><dd className="text-fg-subtle">{repo.settings.use_gitignore ? "respected" : "not applied"}</dd>
              <dt className="text-muted">Exclusions</dt><dd className="text-fg-subtle">{repo.settings.exclusions.length} custom</dd>
            </dl>
            <div className="mt-3"><StatusBadge label={repo.index_state} tone={repo.index_state === "indexed" ? "success" : "neutral"} /></div>
          </section>
        ) : null}

        {repoId ? (
          <section className="max-w-5xl">
            <AnalysisPanel repoId={repoId} />
          </section>
        ) : null}

        <p className="max-w-3xl text-[11px] text-muted">
          CODEATLAS reads real repository files. No repository code is executed, no packages are installed, and unresolved imports are reported rather than hidden.
        </p>
      </div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[10px] border border-border bg-surface p-3">
      <div className="text-[11px] text-muted">{label}</div>
      <div className="mt-1 tabular font-mono text-[16px] font-semibold text-fg">{value}</div>
    </div>
  );
}
