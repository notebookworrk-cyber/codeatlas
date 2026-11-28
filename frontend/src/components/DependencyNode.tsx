import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import { Folder, Package, FileCode2 } from "lucide-react";

export type DependencyNodeData = {
  label: string;
  path: string;
  kind: string;
  language: string | null;
  in_count: number;
  out_count: number;
  file_count: number;
  parse_status: string | null;
  highlight?: string | undefined;
  dim?: boolean | undefined;
};

export type DependencyFlowNode = Node<DependencyNodeData, "dependency">;

const LANG_COLORS: Record<string, string> = {
  python: "#E6B15C",
  javascript: "#E6C15C",
  jsx: "#E6C15C",
  typescript: "#8C9BFA",
  tsx: "#8C9BFA",
};

export function DependencyNode({ data, selected }: NodeProps<DependencyFlowNode>) {
  const Icon = data.kind === "directory" ? Folder : data.kind === "external" ? Package : FileCode2;
  const color = LANG_COLORS[data.language ?? ""] ?? (data.kind === "external" ? "#687181" : "#959CAB");
  const highlight = data.highlight;
  const border = highlight === "direct"
    ? "border-accent ring-1 ring-accent/40"
    : highlight === "indirect"
      ? "border-warning ring-1 ring-warning/30"
      : highlight === "related"
        ? "border-success ring-1 ring-success/30"
        : highlight === "target"
          ? "border-fg ring-1 ring-fg/30"
          : selected
            ? "border-accent ring-1 ring-accent/40"
            : "border-border hover:border-border-strong";

  return (
    <div
      className={`w-[172px] overflow-hidden rounded-[8px] border bg-surface text-left shadow-sm transition-opacity ${border} ${data.dim ? "opacity-30" : ""}`}
    >
      <div className="h-[3px]" style={{ backgroundColor: color }} />
      <div className="flex items-center gap-2 px-2.5 py-2">
        <Icon size={13} className="shrink-0" style={{ color }} aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <div className="truncate font-mono text-[11px] font-medium text-fg">{data.label || "(root)"}</div>
          <div className="truncate font-mono text-[9px] text-muted">{data.path || "root"}</div>
        </div>
      </div>
      <div className="flex items-center justify-between border-t border-border px-2.5 py-1 font-mono text-[9px] text-muted">
        <span>in {data.in_count}</span>
        <span>{data.kind === "directory" ? `${data.file_count} files` : data.kind}</span>
        <span>out {data.out_count}</span>
      </div>
      <Handle type="target" position={Position.Left} className="!h-1.5 !w-1.5 !border-none !bg-muted" />
      <Handle type="source" position={Position.Right} className="!h-1.5 !w-1.5 !border-none !bg-muted" />
    </div>
  );
}
