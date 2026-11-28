import { useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "react-router-dom";
import { useEffect, useState } from "react";

import { FileInspector } from "@/components/FileInspector";
import { FileTree } from "@/components/FileTree";
import { PageHeader } from "@/components/PageHeader";
import { SourceViewer } from "@/components/SourceViewer";
import { apiGet } from "@/services/api";
import type { FileOut, FileTree as FileTreeType, SourceContent } from "@/types/file";
import type { TreeNode } from "@/types/file";

export function RepositoryExplorerPage() {
  const { repoId = "" } = useParams();
  const [searchParams] = useSearchParams();
  const targetPath = searchParams.get("file");
  const [selected, setSelected] = useState<FileOut | null>(null);
  const [selectedPath, setSelectedPath] = useState<string | null>(null);

  useEffect(() => {
    if (!targetPath || !repoId) return;
    let cancelled = false;
    void resolveFile(repoId, targetPath).then((file) => {
      if (!cancelled && file) {
        setSelected(file);
        setSelectedPath(file.relative_path);
      }
    });
    return () => { cancelled = true; };
  }, [targetPath, repoId]);

  const treeQuery = useQuery({
    queryKey: ["tree", repoId],
    queryFn: () => apiGet<FileTreeType>(`/api/repositories/${repoId}/tree`),
    enabled: Boolean(repoId),
  });

  const fileQuery = useQuery({
    queryKey: ["source", repoId, selected?.id],
    queryFn: () => apiGet<SourceContent>(`/api/repositories/${repoId}/files/${selected!.id}/source`),
    enabled: Boolean(selected && !selected.is_binary),
  });

  function onSelectFile(node: TreeNode) {
    setSelectedPath(node.relative_path);
    // Resolve file id from a flat list query isn't available; fetch files search.
    void resolveFile(repoId, node.relative_path).then((f) => setSelected(f));
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageHeader title="Repository Explorer" description="Read-only view of the scanned file structure and source." />
      <div className="flex min-h-0 flex-1">
        <aside className="w-[300px] shrink-0 overflow-auto border-r border-border bg-sidebar p-2">
          {treeQuery.isLoading ? (
            <div className="p-2 text-[12px] text-muted">Loading…</div>
          ) : treeQuery.data?.nodes[0] ? (
            <FileTree node={treeQuery.data.nodes[0]} selectedPath={selectedPath} onSelectFile={onSelectFile} />
          ) : (
            <div className="p-2 text-[12px] text-muted">No files indexed.</div>
          )}
        </aside>
        <section className="flex min-w-0 flex-1 bg-surface">
          {selected?.is_binary ? (
            <div className="p-4 text-[12px] text-muted">Binary file; source not shown.</div>
          ) : (
            <SourceViewer source={fileQuery.data} loading={fileQuery.isLoading} />
          )}
        </section>
        <FileInspector repoId={repoId} file={selected} onClose={() => setSelected(null)} />
      </div>
    </div>
  );
}

async function resolveFile(repoId: string, relativePath: string): Promise<FileOut | null> {
  const page = await apiGet<{ items: FileOut[] }>(
    `/api/repositories/${repoId}/files?page_size=1&search=${encodeURIComponent(relativePath)}`,
  );
  return page.items.find((f) => f.relative_path === relativePath) ?? null;
}
