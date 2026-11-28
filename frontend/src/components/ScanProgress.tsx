import { Loader2 } from "lucide-react";

import type { ScanStatus } from "@/types/repository";

function num(v: unknown): number {
  return typeof v === "number" ? v : 0;
}

export function ScanProgress({ status }: { status: ScanStatus | undefined }) {
  const phase = status?.phase ?? "idle";
  const scanned = num(status?.progress.scanned_files);
  const running = status?.status === "running" || status?.status === "queued";

  return (
    <div className="rounded-[10px] border border-border bg-surface p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {running ? <Loader2 size={14} className="animate-spin text-accent" aria-hidden="true" /> : null}
          <span className="text-[12px] font-medium text-fg">Indexing</span>
        </div>
        <span className="font-mono text-[11px] text-muted">{status?.status ?? "none"}</span>
      </div>
      <div className="mt-2 grid grid-cols-3 gap-2 text-[11px] text-fg-subtle">
        <div><span className="text-muted">Phase</span><div className="font-mono">{phase}</div></div>
        <div><span className="text-muted">Files</span><div className="tabular font-mono">{scanned}</div></div>
        <div><span className="text-muted">Errors</span><div className="tabular font-mono">{num(status?.progress.errors)}</div></div>
      </div>
      {status?.error ? <p className="mt-2 text-[11px] text-error">{status.error}</p> : null}
      {status?.status === "cancelled" ? <p className="mt-2 text-[11px] text-warning">Scan cancelled; partial results may be shown.</p> : null}
    </div>
  );
}
