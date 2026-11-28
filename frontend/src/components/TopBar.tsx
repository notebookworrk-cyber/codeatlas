import { Moon, Search, Sun } from "lucide-react";

import type { Theme } from "@/app/useTheme";

export function TopBar({ theme, onToggleTheme }: { theme: Theme; onToggleTheme: () => void }) {
  return (
    <header className="flex h-12 shrink-0 items-center gap-3 border-b border-border bg-bg px-4">
      <button
        type="button"
        className="flex h-8 items-center gap-2 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle transition-colors hover:border-border-strong hover:bg-hover"
        disabled
        title="Search — available in a later milestone"
        aria-label="Search repository"
      >
        <Search size={14} aria-hidden="true" />
        <span className="w-40 text-left">Search files, symbols…</span>
        <kbd className="rounded border border-border px-1 font-mono text-[10px] text-muted">Ctrl K</kbd>
      </button>

      <div className="flex-1" />

      <button
        type="button"
        onClick={onToggleTheme}
        className="flex h-8 w-8 items-center justify-center rounded-[7px] border border-border bg-surface text-fg-subtle transition-colors hover:bg-hover hover:text-fg"
        aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
        title="Toggle theme"
      >
        {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
      </button>
    </header>
  );
}
