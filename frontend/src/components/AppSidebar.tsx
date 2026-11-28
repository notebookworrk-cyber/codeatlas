import {
  Boxes,
  Files,
  GitBranch,
  Hexagon,
  Info,
  LayoutDashboard,
  Network,
  Search,
  Settings as SettingsIcon,
  Sparkles,
  Waypoints,
} from "lucide-react";
import { NavLink } from "react-router-dom";

import { useRepositoryStore } from "@/stores/repositoryStore";

type NavItem = {
  label: string;
  to?: string | undefined;
  icon: typeof LayoutDashboard;
  enabled: boolean;
};

export function AppSidebar() {
  const current = useRepositoryStore((s) => s.currentRepository);
  const repoPrefix = current ? `/repo/${current.id}` : "";

  const sections: { title: string; items: NavItem[] }[] = [
    {
      title: "Workspace",
      items: [
        { label: "Overview", to: current ? `${repoPrefix}/overview` : "/overview", icon: LayoutDashboard, enabled: true },
        { label: "Architecture", to: current ? `${repoPrefix}/architecture` : undefined, icon: Network, enabled: Boolean(current) },
        { label: "Dependencies", to: current ? `${repoPrefix}/dependencies` : undefined, icon: Waypoints, enabled: Boolean(current) },
        { label: "Repository Explorer", to: current ? `${repoPrefix}/explorer` : undefined, icon: Files, enabled: Boolean(current) },
      ],
    },
    {
      title: "Intelligence",
      items: [
        { label: "Impact Analysis", to: current ? `${repoPrefix}/impact` : undefined, icon: Sparkles, enabled: Boolean(current) },
        { label: "Code Health", to: current ? `${repoPrefix}/health` : undefined, icon: Hexagon, enabled: Boolean(current) },
        { label: "Git Intelligence", to: current ? `${repoPrefix}/git` : undefined, icon: GitBranch, enabled: Boolean(current) },
      ],
    },
    {
      title: "Tools",
      items: [
        { label: "Search", to: current ? `${repoPrefix}/search` : undefined, icon: Search, enabled: Boolean(current) },
        { label: "Documentation", to: current ? `${repoPrefix}/documentation` : undefined, icon: Info, enabled: Boolean(current) },
        { label: "Settings", to: "/settings", icon: SettingsIcon, enabled: true },
      ],
    },
  ];

  return (
    <nav aria-label="Main" className="flex h-full w-[236px] shrink-0 flex-col border-r border-border bg-sidebar">
      <div className="flex h-12 items-center gap-2 px-3">
        <span className="flex h-7 w-7 items-center justify-center rounded-[6px] bg-accent/15 text-accent">
          <Boxes size={16} aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <div className="font-mono text-[13px] font-semibold tracking-tight text-fg">CODEATLAS</div>
          <div className="truncate text-[10px] text-muted">Navigate the complexity of code.</div>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-auto px-2 py-2">
        {sections.map((section) => (
          <div key={section.title} className="mb-3">
            <div className="px-2 py-1.5 text-[10px] font-medium uppercase tracking-wider text-muted">{section.title}</div>
            <ul className="space-y-0.5">
              {section.items.map((item) => <li key={item.label}><SidebarLink item={item} /></li>)}
            </ul>
          </div>
        ))}
      </div>

      <div className="border-t border-border p-3 text-[11px] text-muted">
        <div className="font-medium text-fg-subtle">Current repository</div>
        <div className="mt-0.5 truncate">{current ? current.name : "No repository open"}</div>
        <div className="mt-0.5 truncate font-mono text-[10px]">{current ? current.root_path : ""}</div>
      </div>
    </nav>
  );
}

function SidebarLink({ item }: { item: NavItem }) {
  const Icon = item.icon;
  const base = "group flex items-center gap-2.5 rounded-[7px] px-2 py-1.5 text-[13px] transition-colors duration-150";

  if (!item.enabled || !item.to) {
    return (
      <div className={`${base} cursor-not-allowed text-muted/70`} aria-disabled="true" title={`${item.label} — available in a later milestone`}>
        <Icon size={15} aria-hidden="true" />
        <span className="truncate">{item.label}</span>
      </div>
    );
  }

  return (
    <NavLink
      to={item.to}
      className={({ isActive }) => `${base} ${isActive ? "bg-elevated text-fg" : "text-fg-subtle hover:bg-hover hover:text-fg"}`}
    >
      <Icon size={15} aria-hidden="true" />
      <span className="truncate">{item.label}</span>
    </NavLink>
  );
}
