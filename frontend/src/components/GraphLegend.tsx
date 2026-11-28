import { StatusBadge } from "@/components/StatusBadge";

export function GraphLegend({ truncated, shown, total }: { truncated: boolean; shown: number; total: number }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-[10px] text-muted">
      <StatusBadge label="A → B means A depends on B" tone="accent" />
      <span className="flex items-center gap-1"><span className="inline-block h-[2px] w-4 bg-accent" /> confirmed</span>
      <span className="flex items-center gap-1"><span className="inline-block h-[2px] w-4 border-t border-dashed border-muted" /> inferred</span>
      <span className="tabular font-mono">{shown}/{total} nodes</span>
      {truncated ? <StatusBadge label="scoped" tone="warning" /> : null}
    </div>
  );
}
