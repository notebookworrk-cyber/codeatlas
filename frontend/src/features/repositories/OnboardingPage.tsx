import type { ReactNode } from "react";

import { FolderOpen, History, ShieldCheck } from "lucide-react";

import { EmptyState } from "@/components/EmptyState";

export function OnboardingPage() {
  return (
    <div className="mx-auto max-w-4xl px-6 py-10">
      <div className="mb-8">
        <h1 className="text-[24px] font-semibold tracking-tight text-fg">
          See how your code works together.
        </h1>
        <p className="mt-2 max-w-2xl text-[14px] leading-relaxed text-fg-subtle">
          Open a local repository. CODEATLAS scans its structure, parses supported source files,
          extracts symbols and imports, resolves local dependencies, and builds an evidence-backed
          architecture model. Source code stays on your machine.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <PrimaryActionCard />
        <RecentCard />
      </div>

      <div className="mt-8 grid gap-3 sm:grid-cols-3">
        <Principle icon={<ShieldCheck size={16} />} title="Privacy" body="No cloud, no telemetry, no source uploads. Nothing is executed." />
        <Principle icon={<ShieldCheck size={16} />} title="Accuracy" body="Every dependency has traceable evidence. Unresolved imports are never hidden." />
        <Principle icon={<ShieldCheck size={16} />} title="Read-only" body="Git inspection is read-only. Repository files are never modified." />
      </div>

      <div className="mt-10">
        <EmptyState
          icon={<FolderOpen size={20} />}
          title="No repository open"
          description="Repository selection, scanning, and the architecture explorer arrive in the next milestone. This screen is the real first-launch layout, not placeholder data."
        />
      </div>
    </div>
  );
}

function PrimaryActionCard() {
  return (
    <div className="rounded-[10px] border border-border bg-surface p-5">
      <h2 className="text-[13px] font-semibold text-fg">Open Repository</h2>
      <p className="mt-1 text-[12px] text-fg-subtle">
        Choose a local directory, review scan exclusions, and index it. No setup scripts are run; no
        dependencies are installed.
      </p>
      <button
        type="button"
        disabled
        className="mt-4 inline-flex h-9 items-center gap-2 rounded-[8px] bg-accent px-3.5 text-[13px] font-medium text-[#0E0F14] transition-opacity hover:opacity-90 disabled:opacity-50"
        title="Repository selection is available in the next milestone (M1)"
      >
        <FolderOpen size={15} aria-hidden="true" />
        Open Repository
      </button>
    </div>
  );
}

function RecentCard() {
  return (
    <div className="rounded-[10px] border border-border bg-surface p-5">
      <h2 className="text-[13px] font-semibold text-fg">Open Recent Project</h2>
      <p className="mt-1 text-[12px] text-fg-subtle">
        Previously opened repositories are remembered locally in CODEATLAS metadata.
      </p>
      <div className="mt-4 flex h-9 items-center gap-2 rounded-[8px] border border-dashed border-border px-3 text-[12px] text-muted">
        <History size={14} aria-hidden="true" />
        No recent projects
      </div>
    </div>
  );
}

function Principle({ icon, title, body }: { icon: ReactNode; title: string; body: string }) {
  return (
    <div className="rounded-[10px] border border-border bg-surface p-4">
      <div className="mb-2 text-accent">{icon}</div>
      <div className="text-[12px] font-semibold text-fg">{title}</div>
      <div className="mt-1 text-[12px] text-fg-subtle">{body}</div>
    </div>
  );
}
