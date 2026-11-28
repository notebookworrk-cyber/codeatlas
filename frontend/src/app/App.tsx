import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/AppShell";
import { ArchitecturePage } from "@/features/architecture/ArchitecturePage";
import { OnboardingPage } from "@/features/repositories/OnboardingPage";
import { RepositoryExplorerPage } from "@/features/repositories/RepositoryExplorerPage";
import { OverviewPage } from "@/features/overview/OverviewPage";
import { SettingsPage } from "@/features/settings/SettingsPage";

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<OnboardingPage />} />
        <Route path="repo/:repoId/overview" element={<OverviewPage />} />
        <Route path="repo/:repoId/explorer" element={<RepositoryExplorerPage />} />
        <Route path="repo/:repoId/architecture" element={<ArchitecturePage />} />
        <Route path="overview" element={<OverviewPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
