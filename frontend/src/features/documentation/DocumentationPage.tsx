import { useQuery } from "@tanstack/react-query";
import { Download, FileCode2, FileJson, FileText, Image as ImageIcon } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { apiPost, apiText, downloadText } from "@/services/api";
import type { Documentation } from "@/types/documentation";

type Tab = "markdown" | "html" | "json";

export function DocumentationPage() {
  const { repoId = "" } = useParams();
  const [tab, setTab] = useState<Tab>("markdown");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const doc = useQuery({
    queryKey: ["documentation", repoId],
    queryFn: () => apiPost<Documentation>(`/api/repositories/${repoId}/documentation/generate`),
    enabled: Boolean(repoId),
  });

  async function exportDoc(format: Tab) {
    setBusy(true);
    setError(null);
    try {
      const text = await apiText(`/api/repositories/${repoId}/documentation/export?format=${format}`);
      const ext = format === "markdown" ? "md" : format;
      const mime = format === "json" ? "application/json" : format === "html" ? "text/html" : "text/markdown";
      downloadText(`CODEATLAS-${repoId.slice(0, 8)}-architecture.${ext}`, text, mime);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed");
    } finally {
      setBusy(false);
    }
  }

  async function exportSvg(asPng: boolean) {
    setBusy(true);
    setError(null);
    try {
      const svg = await apiText(`/api/repositories/${repoId}/documentation/graph.svg?granularity=file`);
      if (!asPng) {
        downloadText(`CODEATLAS-${repoId.slice(0, 8)}-graph.svg`, svg, "image/svg+xml");
        return;
      }
      const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
      const image = new Image();
      image.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = image.width || 1200;
        canvas.height = image.height || 800;
        const ctx = canvas.getContext("2d");
        if (ctx) {
          ctx.fillStyle = "#101116";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(image, 0, 0);
          canvas.toBlob((blob) => {
            if (blob) {
              const pngUrl = URL.createObjectURL(blob);
              const anchor = document.createElement("a");
              anchor.href = pngUrl;
              anchor.download = `CODEATLAS-${repoId.slice(0, 8)}-graph.png`;
              anchor.click();
              URL.revokeObjectURL(pngUrl);
            }
          }, "image/png");
        }
        URL.revokeObjectURL(url);
      };
      image.onerror = () => setError("PNG conversion failed; use SVG export instead.");
      image.src = url;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Graph export failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="Documentation"
        description="Deterministic architecture documentation generated from stored analysis. No AI-generated descriptions."
        actions={
          <>
            <button type="button" disabled={busy} onClick={() => exportDoc("markdown")} className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle hover:bg-hover disabled:opacity-50">
              <Download size={13} /> Markdown
            </button>
            <button type="button" disabled={busy} onClick={() => exportDoc("html")} className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle hover:bg-hover disabled:opacity-50">HTML</button>
            <button type="button" disabled={busy} onClick={() => exportDoc("json")} className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle hover:bg-hover disabled:opacity-50">JSON</button>
          </>
        }
      />
      <div className="px-6 py-5">
        {error ? <p className="mb-3 text-[12px] text-error">{error}</p> : null}
        {doc.isLoading ? <p className="text-[12px] text-muted">Generating documentation…</p> : null}
        {doc.data ? (
          <>
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <StatusBadge label={`${doc.data.project.file_count} files`} tone="neutral" />
              <StatusBadge label={`${doc.data.modules.length} modules`} tone="neutral" />
              <StatusBadge label={`${doc.data.dependencies.length} edges`} tone="accent" />
              <StatusBadge label={`${doc.data.cycles.length} cycles`} tone={doc.data.cycles.length ? "warning" : "success"} />
              <span className="flex-1" />
              <button type="button" disabled={busy} onClick={() => exportSvg(false)} className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle hover:bg-hover disabled:opacity-50"><FileCode2 size={13} /> SVG graph</button>
              <button type="button" disabled={busy} onClick={() => exportSvg(true)} className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-border bg-surface px-2.5 text-[12px] text-fg-subtle hover:bg-hover disabled:opacity-50"><ImageIcon size={13} /> PNG graph</button>
            </div>

            <div className="mb-3 flex gap-1" aria-label="Preview format">
              {(["markdown", "html", "json"] as Tab[]).map((t) => (
                <button key={t} type="button" onClick={() => setTab(t)} className={`inline-flex items-center gap-1.5 rounded-[6px] px-2.5 py-1 text-[11px] ${tab === t ? "bg-elevated text-fg" : "text-fg-subtle hover:bg-hover"}`}>
                  {t === "markdown" ? <FileText size={13} /> : t === "html" ? <FileCode2 size={13} /> : <FileJson size={13} />}
                  {t}
                </button>
              ))}
            </div>

            <div className="overflow-hidden rounded-[10px] border border-border bg-surface">
              {tab === "html" ? (
                <iframe title="HTML documentation preview" srcDoc={doc.data ? htmlPreview(doc.data) : ""} className="h-[600px] w-full border-0 bg-bg" />
              ) : (
                <pre className="max-h-[600px] overflow-auto p-4 font-mono text-[11px] leading-relaxed text-fg-subtle">
                  {tab === "markdown" ? markdownPreview(doc.data) : JSON.stringify(doc.data, null, 2)}
                </pre>
              )}
            </div>

            <p className="mt-3 text-[11px] text-muted">{doc.data.parsed_facts_note}</p>
          </>
        ) : null}
      </div>
    </div>
  );
}

function markdownPreview(doc: Documentation): string {
  const p = doc.project;
  return [
    `# ${p.name} — Architecture Documentation`,
    "",
    `- Root: ${p.root_path}`,
    `- Files: ${p.file_count} (${p.source_file_count} source)`,
    `- Languages: ${Object.entries(p.languages).map(([k, v]) => `${k} (${v})`).join(", ")}`,
    "",
    "## Modules",
    ...doc.modules.slice(0, 50).map((m) => `- ${m.path} — ${m.language} / ${m.parse_status}; symbols: ${m.symbols.length}; dependencies: ${m.direct_dependencies.length}`),
    "",
    "## Dependencies",
    ...doc.dependencies.slice(0, 50).map((d) => `- ${d.source} → ${d.target} (L${d.line}): ${d.evidence ?? ""}`),
    "",
    "## Limitations",
    ...doc.limitations.map((l) => `- ${l}`),
  ].join("\n");
}

function htmlPreview(doc: Documentation): string {
  const rows = doc.modules.slice(0, 60).map(
    (m) => `<tr><td><code>${escapeHtml(m.path)}</code></td><td>${escapeHtml(m.language ?? "unknown")}</td><td>${m.symbols.length}</td><td>${m.direct_dependencies.length}</td></tr>`,
  ).join("");
  return `<!doctype html><html><head><meta charset="utf-8"><style>body{margin:0;background:#101116;color:#f4f5f7;font:13px Inter,system-ui,sans-serif;padding:24px}h1{font-size:20px}h2{font-size:14px;margin-top:24px}table{border-collapse:collapse;width:100%;font-size:11px}td{border:1px solid #2b303a;padding:4px 8px}code{font-family:monospace;color:#8c9bfa}</style></head><body>
  <h1>${escapeHtml(doc.project.name)}</h1><p>${doc.project.file_count} files · ${Object.keys(doc.project.languages).length} languages</p>
  <h2>Modules</h2><table><tr><td>Path</td><td>Language</td><td>Symbols</td><td>Deps</td></tr>${rows}</table>
  <h2>Limitations</h2><ul>${doc.limitations.map((l) => `<li>${escapeHtml(l)}</li>`).join("")}</ul></body></html>`;
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" })[c] ?? c);
}
