import type { ReactNode } from "react";

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
      {icon ? (
        <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-[10px] border border-border bg-surface text-accent">
          {icon}
        </div>
      ) : null}
      <h2 className="text-[14px] font-semibold text-fg">{title}</h2>
      {description ? <p className="mt-1.5 max-w-md text-[13px] text-fg-subtle">{description}</p> : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}
