import { useEffect } from "react";
import { Outlet, useNavigate } from "react-router-dom";

import { useTheme } from "@/app/useTheme";
import { AppSidebar } from "@/components/AppSidebar";
import { TopBar } from "@/components/TopBar";
import { useRepositoryStore } from "@/stores/repositoryStore";

export function AppShell() {
  const { theme, toggleTheme } = useTheme();
  const currentRepository = useRepositoryStore((s) => s.currentRepository);
  const navigate = useNavigate();

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (currentRepository) navigate(`/repo/${currentRepository.id}/search`);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [currentRepository, navigate]);

  return (
    <div className="flex h-screen w-full overflow-hidden bg-bg text-fg">
      <AppSidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar theme={theme} onToggleTheme={toggleTheme} />
        <main className="min-h-0 flex-1 overflow-auto">
          <Outlet />
        </main>
        <StatusBar
          repositoryName={currentRepository?.name ?? null}
          indexState={currentRepository?.index_state ?? "no repository"}
        />
      </div>
    </div>
  );
}

function StatusBar({ repositoryName, indexState }: { repositoryName: string | null; indexState: string }) {
  return (
    <div className="flex h-7 items-center justify-between border-t border-border bg-sidebar px-3 text-[11px] text-muted">
      <span className="flex min-w-0 items-center gap-1.5">
        <span className="inline-block h-1.5 w-1.5 shrink-0 rounded-full bg-success" aria-hidden="true" />
        <span className="truncate">
          {repositoryName ? `${repositoryName} · ${indexState}` : "No repository indexed"}
        </span>
      </span>
      <span className="shrink-0 font-mono">CODEATLAS v0.1.0 · local-first</span>
    </div>
  );
}
