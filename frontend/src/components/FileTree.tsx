import { ChevronDown, ChevronRight, FileText, Folder, FolderOpen } from "lucide-react";
import { useState } from "react";

import type { TreeNode } from "@/types/file";

export function FileTree({
  node,
  selectedPath,
  onSelectFile,
  depth = 0,
  initiallyOpen = true,
}: {
  node: TreeNode;
  selectedPath: string | null;
  onSelectFile: (node: TreeNode) => void;
  depth?: number;
  initiallyOpen?: boolean;
}) {
  const [open, setOpen] = useState(initiallyOpen || depth < 1);
  const isDir = node.kind === "directory";
  const selected = !isDir && selectedPath === node.relative_path;

  return (
    <div>
      <button
        type="button"
        onClick={() => (isDir ? setOpen((v) => !v) : onSelectFile(node))}
        className={`flex w-full items-center gap-1.5 rounded-[6px] px-2 py-1 text-left text-[12px] transition-colors ${
          selected ? "bg-elevated text-fg" : "text-fg-subtle hover:bg-hover hover:text-fg"
        }`}
        style={{ paddingLeft: `${8 + depth * 12}px` }}
        aria-expanded={isDir ? open : undefined}
      >
        {isDir ? (
          open ? <ChevronDown size={13} className="shrink-0 text-muted" aria-hidden="true" /> : <ChevronRight size={13} className="shrink-0 text-muted" aria-hidden="true" />
        ) : (
          <span className="w-[13px]" />
        )}
        {isDir ? (
          open ? <FolderOpen size={14} className="shrink-0 text-accent" aria-hidden="true" /> : <Folder size={14} className="shrink-0 text-accent" aria-hidden="true" />
        ) : (
          <FileText size={14} className="shrink-0 text-muted" aria-hidden="true" />
        )}
        <span className="truncate font-mono">{node.name}</span>
      </button>
      {isDir && open ? (
        <div>
          {node.children.map((child) => (
            <FileTree key={child.relative_path} node={child} selectedPath={selectedPath} onSelectFile={onSelectFile} depth={depth + 1} initiallyOpen={false} />
          ))}
        </div>
      ) : null}
    </div>
  );
}
