import { create } from "zustand";

import type { RepositorySummary } from "@/types/repository";

interface RepositoryStore {
  currentRepository: RepositorySummary | null;
  setCurrentRepository: (repo: RepositorySummary | null) => void;
  recentRepositories: RepositorySummary[];
  setRecentRepositories: (repos: RepositorySummary[]) => void;
}

export const useRepositoryStore = create<RepositoryStore>((set) => ({
  currentRepository: null,
  setCurrentRepository: (repo) => set({ currentRepository: repo }),
  recentRepositories: [],
  setRecentRepositories: (repos) => set({ recentRepositories: repos }),
}));
