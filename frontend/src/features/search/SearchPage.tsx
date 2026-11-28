import { useQuery } from "@tanstack/react-query";
import { Braces, FileText, Package, Search as SearchIcon } from "lucide-react";
import { useDeferredValue, useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { Link, useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { apiGet } from "@/services/api";
import type { SearchResponse, SearchResult } from "@/types/search";

export function SearchPage() {
  const { repoId = "" } = useParams();
  const [query, setQuery] = useState("");
  const deferred = useDeferredValue(query);
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => { inputRef.current?.focus(); }, []);

  const results = useQuery({
    queryKey: ["search", repoId, deferred],
    queryFn: () => apiGet<SearchResponse>(`/api/repositories/${repoId}/search?q=${encodeURIComponent(deferred)}`),
    enabled: Boolean(repoId) && deferred.trim().length > 0,
  });

  const items = results.data?.results ?? [];

  useEffect(() => { setActive(0); }, [deferred]);

  function onKeyDown(e: ReactKeyboardEvent) {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => Math.min(i + 1, items.length - 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(i - 1, 0)); }
    if (e.key === "Enter" && items[active]?.file_id) {
      const item = items[active];
      window.location.href = `/repo/${repoId}/explorer?file=${encodeURIComponent(targetPath(item))}`;
    }
  }

  return (
    <div>
      <PageHeader title="Search" description="Search files, symbols and imports in the indexed repository." />
      <div className="px-6 py-5">
        <div className="flex items-center gap-2 rounded-[9px] border border-border bg-surface px-3">
          <SearchIcon size={15} className="text-muted" aria-hidden="true" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Search files, symbols, imports…"
            aria-label="Search repository"
            className="h-11 flex-1 bg-transparent font-mono text-[13px] text-fg placeholder:text-muted focus:outline-none"
          />
          <kbd className="rounded border border-border px-1.5 font-mono text-[10px] text-muted">↑↓ ↵</kbd>
        </div>

        <div className="mt-4 rounded-[9px] border border-border bg-surface">
          <div className="flex items-center justify-between border-b border-border px-3 py-2 text-[11px] text-muted">
            <span>{items.length} results</span>
            {results.data?.truncated ? <StatusBadge label="truncated" tone="warning" /> : null}
          </div>
          {!deferred.trim() ? <p className="p-3 text-[12px] text-muted">Type to search the indexed repository.</p> : null}
          {results.isFetching ? <p className="p-3 text-[12px] text-muted">Searching…</p> : null}
          {items.length === 0 && deferred.trim() && !results.isFetching ? <p className="p-3 text-[12px] text-muted">No matches.</p> : null}
          <ul>
            {items.map((item, i) => <ResultRow key={`${item.kind}-${i}`} item={item} repoId={repoId} active={i === active} onHover={() => setActive(i)} />)}
          </ul>
        </div>
      </div>
    </div>
  );
}

function ResultRow({ item, repoId, active, onHover }: { item: SearchResult; repoId: string; active: boolean; onHover: () => void }) {
  const Icon = item.kind === "file" ? FileText : item.kind === "symbol" ? Braces : Package;
  const inner = (
    <>
      <Icon size={14} className="shrink-0 text-accent" aria-hidden="true" />
      <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-fg">{item.title}</span>
      <span className="max-w-[50%] truncate font-mono text-[10px] text-muted">{item.subtitle}</span>
      <StatusBadge label={item.kind} tone="neutral" />
    </>
  );
  const className = `flex w-full items-center gap-2 border-b border-border px-3 py-2 text-left last:border-0 ${active ? "bg-elevated" : "hover:bg-hover"}`;

  if (item.file_id) {
    return (
      <li>
        <Link to={`/repo/${repoId}/explorer?file=${encodeURIComponent(targetPath(item))}`} className={className} onMouseEnter={onHover}>
          {inner}
        </Link>
      </li>
    );
  }
  return <li><div className={className} onMouseEnter={onHover}>{inner}</div></li>;
}

function targetPath(item: SearchResult): string {
  return item.kind === "file" ? item.title : (item.subtitle.split(" · ")[0] ?? "");
}
