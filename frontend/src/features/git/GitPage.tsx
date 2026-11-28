import { useQuery } from "@tanstack/react-query";
import { GitBranch as GitBranchIcon, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { apiGet, apiPost } from "@/services/api";
import type {
  ArchitectureDelta,
  ChangedFile,
  CommitDetail,
  CommitPage,
  CompareResult,
  GitStatus,
} from "@/types/git";

export function GitPage() {
  const { repoId = "" } = useParams();
  const [selectedSha, setSelectedSha] = useState("");
  const [base, setBase] = useState("");
  const [head, setHead] = useState("");
  const [compare, setCompare] = useState<CompareResult | null>(null);
  const [delta, setDelta] = useState<ArchitectureDelta | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const status = useQuery({ queryKey: ["git-status", repoId], queryFn: () => apiGet<GitStatus>(`/api/repositories/${repoId}/git/status`), enabled: Boolean(repoId) });
  const commits = useQuery({ queryKey: ["git-commits", repoId], queryFn: () => apiGet<CommitPage>(`/api/repositories/${repoId}/git/commits?page_size=100`), enabled: Boolean(repoId) });
  const detail = useQuery({
    queryKey: ["git-commit", repoId, selectedSha],
    queryFn: () => apiGet<CommitDetail>(`/api/repositories/${repoId}/git/commits/${selectedSha}`),
    enabled: Boolean(selectedSha),
  });

  const list = commits.data?.items ?? [];

  async function runCompare(architecture: boolean) {
    if (!base || !head) return;
    setBusy(true);
    setError(null);
    try {
      if (architecture) {
        setDelta(await apiPost<ArchitectureDelta>(`/api/repositories/${repoId}/git/compare-architecture`, { base, head, include_architecture: true }));
        setCompare(null);
      } else {
        setCompare(await apiPost<CompareResult>(`/api/repositories/${repoId}/git/compare`, { base, head }));
        setDelta(null);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Comparison failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader title="Git Intelligence" description="Read-only repository history, commit inspection and architecture evolution. Nothing is checked out, committed or modified." />
      <div className="space-y-4 px-6 py-5">
        <section className="rounded-[10px] border border-border bg-surface p-4">
          {status.isLoading ? <p className="text-[12px] text-muted">Loading…</p> : null}
          {status.data?.is_repo ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <GitBranchIcon size={15} className="text-accent" aria-hidden="true" />
                <span className="font-mono text-[13px] font-semibold text-fg">{status.data.branch ?? `detached ${status.data.head_sha?.slice(0, 12)}`}</span>
                <StatusBadge label={status.data.clean ? "clean" : "changes"} tone={status.data.clean ? "success" : "warning"} />
                <span className="font-mono text-[11px] text-muted">{status.data.head_sha?.slice(0, 12)}</span>
              </div>
              <p className="mt-2 text-[12px] text-fg-subtle">{status.data.head_message}</p>
              <div className="mt-3 grid gap-2 text-[11px] sm:grid-cols-4">
                <Counter label="Modified" items={status.data.modified} />
                <Counter label="Staged" items={status.data.staged} />
                <Counter label="Untracked" items={status.data.untracked} />
                <Counter label="Branches" items={status.data.branches.map((b) => b.name)} />
              </div>
            </>
          ) : status.data ? (
            <p className="text-[12px] text-warning">Not a Git repository. {status.data.error}</p>
          ) : null}
        </section>

        <section className="rounded-[10px] border border-border bg-surface">
          <div className="border-b border-border px-4 py-2 text-[11px] font-medium text-fg">Commit history</div>
          <div className="max-h-64 overflow-auto">
            {list.map((c) => (
              <button key={c.sha} type="button" onClick={() => setSelectedSha(c.sha)} className={`flex w-full items-center justify-between gap-3 border-b border-border px-4 py-2 text-left last:border-0 ${selectedSha === c.sha ? "bg-elevated" : "hover:bg-hover"}`}>
                <span className="truncate font-mono text-[11px] text-fg-subtle">{c.message}</span>
                <span className="shrink-0 font-mono text-[10px] text-muted">{c.short} · {c.author}</span>
              </button>
            ))}
          </div>
        </section>

        {detail.data ? (
          <section className="rounded-[10px] border border-border bg-surface">
            <div className="border-b border-border px-4 py-2 text-[11px] font-medium text-fg">
              Commit {detail.data.commit.short} · {detail.data.files.length} files
            </div>
            <FileChanges files={detail.data.files} />
          </section>
        ) : null}

        <section className="rounded-[10px] border border-border bg-surface p-4">
          <h2 className="text-[13px] font-semibold text-fg">Compare commits</h2>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <select value={base} onChange={(e) => setBase(e.target.value)} aria-label="Base commit" className="h-8 max-w-xs rounded-[7px] border border-border bg-bg px-2 font-mono text-[11px] text-fg">
              <option value="">Base commit…</option>
              {list.map((c) => <option key={c.sha} value={c.sha}>{c.short} {c.message.slice(0, 40)}</option>)}
            </select>
            <select value={head} onChange={(e) => setHead(e.target.value)} aria-label="Head commit" className="h-8 max-w-xs rounded-[7px] border border-border bg-bg px-2 font-mono text-[11px] text-fg">
              <option value="">Head commit…</option>
              {list.map((c) => <option key={c.sha} value={c.sha}>{c.short} {c.message.slice(0, 40)}</option>)}
            </select>
            <button type="button" disabled={!base || !head || busy} onClick={() => runCompare(false)} className="h-8 rounded-[7px] bg-accent px-3 text-[12px] font-medium text-on-accent disabled:opacity-50">Compare files</button>
            <button type="button" disabled={!base || !head || busy} onClick={() => runCompare(true)} className="h-8 rounded-[7px] border border-border bg-surface px-3 text-[12px] text-fg-subtle hover:bg-hover disabled:opacity-50">Compare architecture</button>
          </div>
          {error ? <p className="mt-2 text-[11px] text-error">{error}</p> : null}

          {compare ? (
            <div className="mt-3">
              <div className="flex flex-wrap gap-2">
                <StatusBadge label={`${compare.added} added`} tone="success" />
                <StatusBadge label={`${compare.modified} modified`} tone="accent" />
                <StatusBadge label={`${compare.deleted} deleted`} tone="error" />
                <StatusBadge label={`${compare.renamed} renamed`} tone="warning" />
              </div>
              <div className="mt-2"><FileChanges files={compare.changes} /></div>
            </div>
          ) : null}

          {delta ? (
            <div className="mt-3 grid gap-2 text-[11px] sm:grid-cols-2">
              <DeltaList title="Added modules" items={delta.added_nodes} tone="success" />
              <DeltaList title="Removed modules" items={delta.removed_nodes} tone="error" />
              <DeltaList title="New dependencies" items={delta.added_edges.map((e) => `${e[0]} → ${e[1]}`)} tone="accent" />
              <DeltaList title="Removed dependencies" items={delta.removed_edges.map((e) => `${e[0]} → ${e[1]}`)} tone="warning" />
              <DeltaList title="New cycles" items={delta.new_cycles.map((c) => c.join(" → "))} tone="warning" />
              <DeltaList title="Removed cycles" items={delta.removed_cycles.map((c) => c.join(" → "))} tone="success" />
            </div>
          ) : null}
        </section>

        <p className="flex items-center gap-2 text-[11px] text-muted"><ShieldCheck size={13} /> Git operations are read-only. No checkout, reset, commit or push is performed.</p>
      </div>
    </div>
  );
}

function Counter({ label, items }: { label: string; items: string[] }) {
  return (
    <div className="rounded-[7px] border border-border bg-bg p-2">
      <div className="text-[10px] text-muted">{label}: {items.length}</div>
      <div className="mt-1 truncate font-mono text-[10px] text-fg-subtle">{items.slice(0, 3).join(", ") || "—"}</div>
    </div>
  );
}

function FileChanges({ files }: { files: ChangedFile[] }) {
  return (
    <div className="max-h-80 overflow-auto">
      {files.length === 0 ? <p className="p-3 text-[11px] text-muted">No file changes.</p> : null}
      {files.map((f, i) => (
        <details key={`${f.path}-${i}`} className="border-b border-border px-4 py-2 last:border-0">
          <summary className="flex cursor-pointer items-center justify-between gap-2 text-[11px]">
            <span className="truncate font-mono text-fg-subtle">{f.path}</span>
            <StatusBadge label={f.status} tone={f.status === "A" ? "success" : f.status === "D" ? "error" : "neutral"} />
          </summary>
          {f.patch ? <pre className="mt-2 overflow-auto rounded-[6px] bg-bg p-2 font-mono text-[10px] leading-relaxed text-fg-subtle">{f.patch}</pre> : null}
        </details>
      ))}
    </div>
  );
}

function DeltaList({ title, items, tone }: { title: string; items: string[]; tone: "success" | "error" | "accent" | "warning" }) {
  return (
    <div className="rounded-[7px] border border-border bg-bg p-2">
      <div className="mb-1"><StatusBadge label={title} tone={tone} /></div>
      {items.length === 0 ? <div className="text-[10px] text-muted">None</div> : null}
      {items.slice(0, 20).map((item, i) => <div key={i} className="truncate font-mono text-[10px] text-fg-subtle">{item}</div>)}
    </div>
  );
}
