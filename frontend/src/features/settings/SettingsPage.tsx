import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";

export function SettingsPage() {
  return (
    <div>
      <PageHeader title="Settings" description="Theme, scan exclusions, and local data location." />
      <div className="space-y-4 px-6 py-5">
        <section className="max-w-2xl rounded-[10px] border border-border bg-surface p-4">
          <h2 className="text-[13px] font-semibold text-fg">Local data</h2>
          <p className="mt-1 text-[12px] text-fg-subtle">
            Indexed metadata is stored in a SQLite database outside analyzed repositories. The exact
            path is reported by <code className="font-mono">GET /api/system/info</code>. No source
            code is uploaded; no telemetry is collected.
          </p>
          <div className="mt-3">
            <StatusBadge label="local-first" tone="success" />
          </div>
        </section>
      </div>
    </div>
  );
}
