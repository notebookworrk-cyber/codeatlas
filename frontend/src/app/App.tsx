import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/AppShell";
import { ArchitecturePage } from "@/features/architecture/ArchitecturePage";
import { DependenciesPage } from "@/features/dependencies/DependenciesPage";
import { GitPage } from "@/features/git/GitPage";
import { CodeHealthPage } from "@/features/health/CodeHealthPage";
import { DocumentationPage } from "@/features/documentation/DocumentationPage";
import { SearchPage } from "@/features/search/SearchPage";
import { ImpactPage } from "@/features/impact/ImpactPage";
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
        <Route path="repo/:repoId/dependencies" element={<DependenciesPage />} />
        <Route path="repo/:repoId/impact" element={<ImpactPage />} />
        <Route path="repo/:repoId/git" element={<GitPage />} />
        <Route path="repo/:repoId/health" element={<CodeHealthPage />} />
        <Route path="repo/:repoId/documentation" element={<DocumentationPage />} />
        <Route path="repo/:repoId/search" element={<SearchPage />} />
        <Route path="overview" element={<OverviewPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
