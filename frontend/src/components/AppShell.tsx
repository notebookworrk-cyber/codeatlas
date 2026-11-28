import type { ReactNode } from "react";
import { Outlet } from "react-router-dom";

import { useTheme } from "@/app/useTheme";
import { AppSidebar } from "@/components/AppSidebar";
import { TopBar } from "@/components/TopBar";

export function AppShell() {
  const { theme, toggleTheme } = useTheme();

  return (
    <div className="flex h-screen w-full overflow-hidden bg-bg text-fg">
      <AppSidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar theme={theme} onToggleTheme={toggleTheme} />
        <main className="min-h-0 flex-1 overflow-auto">
          <Outlet />
        </main>
        <StatusBar />
      </div>
    </div>
  );
}

function StatusBar() {
  return (
    <div className="flex h-7 items-center justify-between border-t border-border bg-sidebar px-3 text-[11px] text-muted">
      <span className="flex items-center gap-1.5">
        <span className="inline-block h-1.5 w-1.5 rounded-full bg-success" aria-hidden="true" />
        <span>No repository indexed</span>
      </span>
      <span className="font-mono">CODEATLAS v0.1.0 · local-first</span>
    </div>
  );
}

// Re-exported for callers that render the shell with explicit children.
export type AppShellProps = { children?: ReactNode };
