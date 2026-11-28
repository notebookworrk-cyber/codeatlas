import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Play, RefreshCw, Square } from "lucide-react";
import { useEffect, useState } from "react";

import { StatusBadge } from "@/components/StatusBadge";
import { ApiRequestError, apiGet, apiPost } from "@/services/api";
import type { AnalysisStatus, AnalysisSummary } from "@/types/analysis";

const RUNNING = new Set(["queued", "running"]);
const TERMINAL = new Set(["completed", "completed_with_errors", "failed", "cancelled", "interrupted"]);

function messageOf(error: unknown): string {
  if (error instanceof ApiRequestError) return error.message;
  return error instanceof Error ? error.message : "Analysis request failed.";
}

export function AnalysisPanel({ repoId }: { repoId: string }) {
  const queryClient = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const statusQuery = useQuery({
    queryKey: ["analysis", repoId],
    queryFn: () => apiGet<AnalysisStatus>(`/api/repositories/${repoId}/analysis`),
    enabled: Boolean(repoId),
    refetchInterval: (query) => (RUNNING.has(query.state.data?.status ?? "") ? 1000 : false),
  });
  const summaryQuery = useQuery({
    queryKey: ["analysis-summary", repoId],
    queryFn: () => apiGet<AnalysisSummary>(`/api/repositories/${repoId}/analysis-summary`),
    enabled: Boolean(repoId),
  });

  const status = statusQuery.data?.status ?? "none";
  const running = RUNNING.has(status);
  const summary = summaryQuery.data;

  useEffect(() => {
    if (!TERMINAL.has(status)) return;
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ["analysis-summary", repoId] }),
      queryClient.invalidateQueries({ queryKey: ["symbols", repoId] }),
      queryClient.invalidateQueries({ queryKey: ["imports", repoId] }),
      queryClient.invalidateQueries({ queryKey: ["deps-out", repoId] }),
      queryClient.invalidateQueries({ queryKey: ["deps-in", repoId] }),
      queryClient.invalidateQueries({ queryKey: ["cycles", repoId] }),
      queryClient.invalidateQueries({ queryKey: ["architecture", repoId] }),
      queryClient.invalidateQueries({ queryKey: ["tree", repoId] }),
    ]);
  }, [status, repoId, queryClient]);

  async function start(mode: "incremental" | "full") {
    setBusy(true);
    setActionError(null);
    try {
      await apiPost(`/api/repositories/${repoId}/analysis`, { mode });
      await statusQuery.refetch();
    } catch (error) {
      setActionError(messageOf(error));
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    setBusy(true);
    try {
      await apiPost(`/api/repositories/${repoId}/analysis/cancel`, {});
      await statusQuery.refetch();
    } catch (error) {
      setActionError(messageOf(error));
    } finally {
      setBusy(false);
    }
  }

  const progress = statusQuery.data?.progress ?? {};
  const total = Number(progress.files_total ?? 0);
  const processed = Number(progress.files_processed ?? 0);
  const percent = total > 0 ? Math.min(100, Math.round((processed / total) * 100)) : 0;

  return (
    <section className="rounded-[10px] border border-border bg-surface p-4" aria-label="Analysis status">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[13px] font-semibold text-fg">Code intelligence</h2>
          <p className="mt-0.5 text-[11px] text-muted">
            Evidence-backed parsing, symbol extraction and dependency resolution.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge
            label={status}
            tone={status === "completed" ? "success" : status === "failed" ? "error" : running ? "accent" : "neutral"}
          />
          <button
            type="button"
            onClick={() => void start("incremental")}
            disabled={running || busy || !repoId}
            className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-bg px-2.5 text-[12px] text-fg-subtle hover:bg-hover hover:text-fg disabled:opacity-50"
          >
            {running ? <Loader2 size={13} className="animate-spin" aria-hidden="true" /> : <Play size={13} aria-hidden="true" />}
            Analyze
          </button>
          <button
            type="button"
            onClick={() => void start("full")}
            disabled={running || busy || !repoId}
            className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-bg px-2.5 text-[12px] text-fg-subtle hover:bg-hover hover:text-fg disabled:opacity-50"
          >
            <RefreshCw size={13} aria-hidden="true" /> Full reanalysis
          </button>
          {running ? (
            <button
              type="button"
              onClick={() => void cancel()}
              disabled={busy}
              className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-bg px-2.5 text-[12px] text-fg-subtle hover:bg-hover hover:text-fg"
            >
              <Square size={13} aria-hidden="true" /> Cancel
            </button>
          ) : null}
        </div>
      </div>

      {actionError ? <p className="mt-3 text-[12px] text-error">{actionError}</p> : null}
      {statusQuery.isError ? (
        <p className="mt-3 text-[12px] text-error">{messageOf(statusQuery.error)}</p>
      ) : null}
      {statusQuery.data?.error ? <p className="mt-3 text-[12px] text-error">{statusQuery.data.error}</p> : null}

      {running ? (
        <div className="mt-4">
          <div className="mb-1 flex justify-between text-[11px] text-muted">
            <span>{statusQuery.data?.stage ?? "FILE_SELECTION"}</span>
            <span>{processed}/{total}</span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-elevated">
            <div className="h-full bg-accent transition-[width]" style={{ width: `${percent}%` }} />
          </div>
        </div>
      ) : null}

      <div className="mt-4 grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <Metric label="Symbols" value={summary?.symbols ?? 0} />
        <Metric label="Imports" value={summary?.imports ?? 0} />
        <Metric label="Local deps" value={summary?.resolved_local ?? 0} />
        <Metric label="External" value={summary?.external_declared ?? 0} />
        <Metric label="Unresolved" value={summary?.unresolved ?? 0} tone="warning" />
        <Metric label="Cycles" value={summary?.cycles ?? 0} tone="warning" />
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div className="text-[11px] text-muted">
          Parsed {summary?.parsed ?? 0} · partial {summary?.partial ?? 0} · failed {summary?.failed ?? 0}
          {" · "}unsupported {summary?.unsupported ?? 0} · skipped {summary?.skipped ?? 0}
          {statusQuery.data?.started_at ? <div className="mt-1">Last run {statusQuery.data.started_at}</div> : null}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(summary?.languages ?? {}).map(([language, count]) => (
            <StatusBadge key={language} label={`${language} ${count}`} tone="neutral" />
          ))}
        </div>
      </div>
    </section>
  );
}

function Metric({ label, value, tone }: { label: string; value: number; tone?: "warning" }) {
  return (
    <div className="rounded-[8px] border border-border bg-bg p-2.5">
      <div className="text-[10px] uppercase tracking-wide text-muted">{label}</div>
      <div className={`mt-1 font-mono text-[16px] font-semibold ${tone === "warning" && value > 0 ? "text-warning" : "text-fg"}`}>
        {value}
      </div>
    </div>
  );
}
