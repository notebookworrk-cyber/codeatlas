type Tone = "neutral" | "success" | "warning" | "error" | "accent" | "muted";

const TONES: Record<Tone, string> = {
  neutral: "border-border bg-surface text-fg-subtle",
  success: "border-success/30 bg-success/10 text-success",
  warning: "border-warning/30 bg-warning/10 text-warning",
  error: "border-error/30 bg-error/10 text-error",
  accent: "border-accent/30 bg-accent/10 text-accent",
  muted: "border-border bg-surface text-muted",
};

export function StatusBadge({ label, tone = "neutral" }: { label: string; tone?: Tone }) {
  return (
    <span
      className={`inline-flex items-center rounded-[5px] border px-1.5 py-0.5 font-mono text-[10px] font-medium ${TONES[tone]}`}
    >
      {label}
    </span>
  );
}
