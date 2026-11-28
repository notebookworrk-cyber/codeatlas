import { useQuery } from "@tanstack/react-query";
import { Moon, Save, Sun } from "lucide-react";
import { useEffect, useState } from "react";

import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { useTheme } from "@/app/useTheme";
import { apiGet, apiPut } from "@/services/api";
import { useRepositoryStore } from "@/stores/repositoryStore";
import type { Repository } from "@/types/repository";

export function SettingsPage() {
  const { theme, toggleTheme } = useTheme();
  const current = useRepositoryStore((s) => s.currentRepository);
  const [exclusions, setExclusions] = useState("");
  const [useGitignore, setUseGitignore] = useState(true);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const system = useQuery({ queryKey: ["system-info"], queryFn: () => apiGet<{ data_dir: string; version: string; app_name: string; source_local_only: boolean }>("/api/system/info") });
  const repo = useQuery({
    queryKey: ["repository-settings", current?.id],
    queryFn: () => apiGet<Repository>(`/api/repositories/${current?.id ?? ""}`),
    enabled: Boolean(current),
  });

  useEffect(() => {
    if (repo.data) {
      setExclusions(repo.data.settings.exclusions.join("\n"));
      setUseGitignore(repo.data.settings.use_gitignore);
    }
  }, [repo.data]);

  async function save() {
    if (!current) return;
    setError(null);
    setSaved(false);
    try {
      await apiPut(`/api/repositories/${current.id}/settings`, {
        exclusions: exclusions.split(/\r?\n/).map((s) => s.trim()).filter(Boolean),
        use_gitignore: useGitignore,
      });
      setSaved(true);
      void repo.refetch();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    }
  }

  return (
    <div>
      <PageHeader title="Settings" description="Theme, scan exclusions and local data location." />
      <div className="max-w-3xl space-y-4 px-6 py-5">
        <section className="rounded-[10px] border border-border bg-surface p-4">
          <h2 className="text-[13px] font-semibold text-fg">Appearance</h2>
          <p className="mt-1 text-[12px] text-fg-subtle">Theme is stored in this browser and applied immediately.</p>
          <button type="button" onClick={toggleTheme} className="mt-3 inline-flex h-8 items-center gap-2 rounded-[7px] border border-border bg-bg px-3 text-[12px] text-fg-subtle hover:bg-hover">
            {theme === "dark" ? <Sun size={14} /> : <Moon size={14} />}
            Switch to {theme === "dark" ? "light" : "dark"} theme
          </button>
        </section>

        <section className="rounded-[10px] border border-border bg-surface p-4">
          <h2 className="text-[13px] font-semibold text-fg">Local data</h2>
          <p className="mt-1 text-[12px] text-fg-subtle">Indexed metadata is stored in SQLite outside analyzed repositories. No source code is uploaded; no telemetry is collected.</p>
          <dl className="mt-3 grid grid-cols-[110px_1fr] gap-y-1 text-[11px]">
            <dt className="text-muted">Data directory</dt>
            <dd className="break-all font-mono text-fg-subtle">{system.data?.data_dir ?? "—"}</dd>
            <dt className="text-muted">Version</dt>
            <dd className="font-mono text-fg-subtle">{system.data?.version ?? "—"}</dd>
          </dl>
          <div className="mt-3 flex gap-2">
            <StatusBadge label="local-first" tone="success" />
            {system.data?.source_local_only ? <StatusBadge label="no uploads" tone="success" /> : null}
          </div>
        </section>

        <section className="rounded-[10px] border border-border bg-surface p-4">
          <h2 className="text-[13px] font-semibold text-fg">Scan exclusions</h2>
          <p className="mt-1 text-[12px] text-fg-subtle">
            {current ? `Applies to ${current.name}. Built-in exclusions are always applied.` : "Open a repository to edit its exclusions."}
          </p>
          <label className="mt-3 flex items-center gap-2 text-[12px] text-fg-subtle">
            <input type="checkbox" checked={useGitignore} onChange={(e) => setUseGitignore(e.target.checked)} disabled={!current} />
            Respect .gitignore
          </label>
          <textarea
            value={exclusions}
            onChange={(e) => setExclusions(e.target.value)}
            disabled={!current}
            rows={5}
            placeholder="*.log&#10;docs/generated/"
            className="mt-2 w-full rounded-[8px] border border-border bg-bg px-3 py-2 font-mono text-[11px] text-fg placeholder:text-muted focus:border-accent disabled:opacity-50"
          />
          <div className="mt-3 flex items-center gap-2">
            <button type="button" onClick={save} disabled={!current} className="inline-flex h-8 items-center gap-2 rounded-[7px] bg-accent px-3 text-[12px] font-medium text-on-accent disabled:opacity-50">
              <Save size={13} /> Save exclusions
            </button>
            {saved ? <StatusBadge label="saved" tone="success" /> : null}
            {error ? <span className="text-[11px] text-error">{error}</span> : null}
          </div>
          <p className="mt-2 text-[10px] text-muted">Re-run an incremental refresh from Overview after changing exclusions.</p>
        </section>
      </div>
    </div>
  );
}
