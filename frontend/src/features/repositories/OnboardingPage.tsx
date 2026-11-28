import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { FolderOpen, History, Loader2, ShieldCheck } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { StatusBadge } from "@/components/StatusBadge";
import { apiGet, apiPost } from "@/services/api";
import { useRepositoryStore } from "@/stores/repositoryStore";
import type {
  Repository,
  RepositoryInspection,
  RepositorySummary,
} from "@/types/repository";

export function OnboardingPage() {
  return (
    <div className="mx-auto max-w-4xl px-6 py-10">
      <div className="mb-8">
        <h1 className="text-[24px] font-semibold tracking-tight text-fg">
          See how your code works together.
        </h1>
        <p className="mt-2 max-w-2xl text-[14px] leading-relaxed text-fg-subtle">
          Open a local repository. CODEATLAS scans its structure, parses supported source files,
          extracts symbols and imports, resolves local dependencies, and builds an evidence-backed
          architecture model. Source code stays on your machine; nothing is executed.
        </p>
      </div>

      <OpenRepositoryPanel />

      <div className="mt-8 grid gap-3 sm:grid-cols-3">
        <Principle icon={<ShieldCheck size={16} />} title="Privacy" body="No cloud, no telemetry, no source uploads. Nothing is executed." />
        <Principle icon={<ShieldCheck size={16} />} title="Accuracy" body="Every dependency has traceable evidence. Unresolved imports are never hidden." />
        <Principle icon={<ShieldCheck size={16} />} title="Read-only" body="Git inspection is read-only. Repository files are never modified." />
      </div>
    </div>
  );
}

function Principle({ icon, title, body }: { icon: ReactNode; title: string; body: string }) {
  return (
    <div className="rounded-[10px] border border-border bg-surface p-4">
      <div className="mb-2 text-accent">{icon}</div>
      <div className="text-[12px] font-semibold text-fg">{title}</div>
      <div className="mt-1 text-[12px] text-fg-subtle">{body}</div>
    </div>
  );
}

function OpenRepositoryPanel() {
  const navigate = useNavigate();
  const setCurrentRepository = useRepositoryStore((s) => s.setCurrentRepository);
  const setRecentRepositories = useRepositoryStore((s) => s.setRecentRepositories);

  const [path, setPath] = useState("");
  const [name, setName] = useState("");
  const [useGitignore, setUseGitignore] = useState(true);
  const [exclusionsText, setExclusionsText] = useState("");
  const [inspection, setInspection] = useState<RepositoryInspection | null>(null);
  const [recent, setRecent] = useState<RepositorySummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [picking, setPicking] = useState(false);

  const loadRecent = useCallback(async () => {
    try {
      const list = await apiGet<{ items: RepositorySummary[] }>("/api/repositories");
      setRecent(list.items);
      setRecentRepositories(list.items);
    } catch {
      /* ignore */
    }
  }, [setRecentRepositories]);

  useEffect(() => {
    void loadRecent();
  }, [loadRecent]);

  function exclusions(): string[] {
    return exclusionsText
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
  }

  async function pickFolder() {
    setPicking(true);
    setError(null);
    try {
      const res = await apiPost<{ path: string | null }>("/api/repositories/pick-directory", {});
      if (res.path) {
        setPath(res.path);
        setName("");
        setInspection(null);
      }
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setPicking(false);
    }
  }

  async function inspect() {
    setError(null);
    setInspection(null);
    if (!path.trim()) {
      setError("Enter a repository path or choose a folder.");
      return;
    }
    setBusy(true);
    try {
      const result = await apiPost<RepositoryInspection>("/api/repositories/inspect", {
        path,
        exclusions: exclusions(),
        use_gitignore: useGitignore,
      });
      setInspection(result);
      if (!name) setName(result.name);
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  async function openRecent(repo: RepositorySummary) {
    setCurrentRepository(repo);
    navigate(`/repo/${repo.id}/overview`);
  }

  async function openAndIndex() {
    setError(null);
    setBusy(true);
    try {
      const repo = await apiPost<Repository>("/api/repositories", {
        path,
        name: name || undefined,
        exclusions: exclusions(),
        use_gitignore: useGitignore,
        start_scan: false,
      });
      setCurrentRepository({
        id: repo.id,
        name: repo.name,
        root_path: repo.root_path,
        created_at: repo.created_at,
        last_indexed_at: repo.last_indexed_at,
        index_state: repo.index_state,
      });
      await apiPost(`/api/repositories/${repo.id}/scan`, { mode: "full" });
      navigate(`/repo/${repo.id}/overview`);
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <section className="rounded-[10px] border border-border bg-surface p-5">
        <h2 className="text-[13px] font-semibold text-fg">Open Repository</h2>
        <p className="mt-1 text-[12px] text-fg-subtle">
          Choose a local directory, review scan exclusions, and index it. No setup scripts run; no
          dependencies are installed; the repository is not modified.
        </p>

        <div className="mt-4 flex flex-col gap-2 sm:flex-row">
          <button
            type="button"
            onClick={pickFolder}
            disabled={picking}
            className="inline-flex h-9 items-center gap-2 rounded-[8px] bg-accent px-3.5 text-[13px] font-medium text-on-accent transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {picking ? <Loader2 size={15} className="animate-spin" aria-hidden="true" /> : <FolderOpen size={15} aria-hidden="true" />}
            Choose folder…
          </button>
          <input
            value={path}
            onChange={(e) => setPath(e.target.value)}
            placeholder="C:\path\to\repository or /path/to/repository"
            className="h-9 flex-1 rounded-[8px] border border-border bg-bg px-3 font-mono text-[12px] text-fg placeholder:text-muted focus:border-accent"
            aria-label="Repository path"
          />
          <button
            type="button"
            onClick={inspect}
            disabled={busy}
            className="h-9 rounded-[8px] border border-border bg-surface px-3.5 text-[13px] text-fg-subtle hover:bg-hover hover:text-fg disabled:opacity-50"
          >
            Inspect
          </button>
        </div>

        <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Project name (optional)"
            className="h-9 w-full rounded-[8px] border border-border bg-bg px-3 text-[12px] text-fg placeholder:text-muted focus:border-accent sm:max-w-xs"
            aria-label="Project name"
          />
          <label className="flex items-center gap-2 text-[12px] text-fg-subtle">
            <input type="checkbox" checked={useGitignore} onChange={(e) => setUseGitignore(e.target.checked)} />
            Respect .gitignore
          </label>
        </div>

        {inspection ? <InspectionCard inspection={inspection} exclusionsText={exclusionsText} onChangeExclusions={setExclusionsText} /> : null}

        {!inspection ? (
          <div className="mt-4">
            <label className="text-[11px] text-muted">Additional exclusions (one gitwildmatch pattern per line)</label>
            <textarea
              value={exclusionsText}
              onChange={(e) => setExclusionsText(e.target.value)}
              placeholder={"node_modules\n*.log\ndocs/generated/"}
              rows={3}
              className="mt-1 w-full rounded-[8px] border border-border bg-bg px-3 py-2 font-mono text-[11px] text-fg placeholder:text-muted focus:border-accent"
            />
          </div>
        ) : null}

        {error ? <p className="mt-3 text-[12px] text-error">{error}</p> : null}

        <div className="mt-4">
          <button
            type="button"
            onClick={openAndIndex}
            disabled={busy || !path.trim()}
            className="inline-flex h-9 items-center gap-2 rounded-[8px] bg-accent px-3.5 text-[13px] font-medium text-on-accent transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {busy ? <Loader2 size={15} className="animate-spin" aria-hidden="true" /> : null}
            Open & index
          </button>
        </div>
      </section>

      <RecentProjects recent={recent} onOpen={openRecent} />
    </div>
  );
}

function InspectionCard({
  inspection,
  exclusionsText,
  onChangeExclusions,
}: {
  inspection: RepositoryInspection;
  exclusionsText: string;
  onChangeExclusions: (v: string) => void;
}) {
  return (
    <div className="mt-4 rounded-[9px] border border-border bg-bg p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-[13px] font-semibold text-fg">{inspection.name}</span>
        {inspection.is_git_repo ? <StatusBadge label={`git · ${inspection.git_branch ?? "detached"}`} tone="accent" /> : <StatusBadge label="not a git repo" tone="muted" />}
        <span className="font-mono text-[11px] text-muted">{inspection.path}</span>
      </div>
      <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] text-fg-subtle sm:grid-cols-4">
        <div><span className="text-muted">Estimated files</span><div className="tabular font-mono">{inspection.estimated_file_count}</div></div>
        <div><span className="text-muted">Size</span><div className="tabular font-mono">{formatBytes(inspection.size_bytes)}</div></div>
        <div><span className="text-muted">Languages</span><div className="tabular font-mono">{inspection.detected_languages.length}</div></div>
        <div><span className="text-muted">Readable</span><div className="font-mono">{inspection.can_read ? "yes" : "no"}</div></div>
      </div>
      {inspection.detected_languages.length ? (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {inspection.detected_languages.slice(0, 8).map((l) => (
            <StatusBadge key={l.language} label={`${l.language} ${l.count}`} tone="neutral" />
          ))}
        </div>
      ) : null}
      {inspection.warnings.length ? (
        <ul className="mt-2 list-disc pl-4 text-[11px] text-warning">
          {inspection.warnings.map((w, i) => <li key={i}>{w}</li>)}
        </ul>
      ) : null}
      <div className="mt-3">
        <label className="text-[11px] text-muted">Scan exclusions (gitwildmatch, one per line). Defaults are always applied.</label>
        <textarea
          value={exclusionsText}
          onChange={(e) => onChangeExclusions(e.target.value)}
          rows={4}
          className="mt-1 w-full rounded-[8px] border border-border bg-bg px-3 py-2 font-mono text-[11px] text-fg focus:border-accent"
          placeholder={inspection.default_exclusions.slice(0, 6).join("\n")}
        />
        <p className="mt-1 text-[10px] text-muted">
          Built-in: {inspection.default_exclusions.slice(0, 8).join(", ")}
          {inspection.default_exclusions.length > 8 ? "…" : ""}
        </p>
      </div>
    </div>
  );
}

function RecentProjects({ recent, onOpen }: { recent: RepositorySummary[]; onOpen: (r: RepositorySummary) => void }) {
  return (
    <section className="rounded-[10px] border border-border bg-surface p-5">
      <h2 className="text-[13px] font-semibold text-fg">Open Recent Project</h2>
      <p className="mt-1 text-[12px] text-fg-subtle">Previously opened repositories are remembered locally in CODEATLAS metadata.</p>
      {recent.length === 0 ? (
        <div className="mt-4 flex h-9 items-center gap-2 rounded-[8px] border border-dashed border-border px-3 text-[12px] text-muted">
          <History size={14} aria-hidden="true" />
          No recent projects
        </div>
      ) : (
        <ul className="mt-3 divide-y divide-border">
          {recent.map((repo) => (
            <li key={repo.id}>
              <button type="button" onClick={() => onOpen(repo)} className="flex w-full items-center justify-between gap-3 py-2.5 text-left hover:bg-hover">
                <div className="min-w-0">
                  <div className="truncate font-mono text-[12px] text-fg">{repo.name}</div>
                  <div className="truncate font-mono text-[11px] text-muted">{repo.root_path}</div>
                </div>
                <span className="shrink-0 font-mono text-[10px] text-muted">{repo.index_state}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function messageOf(e: unknown): string {
  if (e instanceof Error) return e.message;
  return "Unknown error";
}

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}
