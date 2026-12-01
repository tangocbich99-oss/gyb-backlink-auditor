import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { apiClient } from "../services/api";
import type { Project } from "../types/api";

interface ProjectContextValue {
  projects: Project[];
  selectedProjectId: string;
  selectedProject: Project | null;
  setSelectedProjectId: (id: string) => void;
  refreshProjects: (selectId?: string) => Promise<void>;
  loadingProjects: boolean;
}

const ProjectCtx = createContext<ProjectContextValue | undefined>(undefined);

export function ProjectProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [loadingProjects, setLoadingProjects] = useState(true);

  const refreshProjects = useCallback(async (selectId?: string) => {
    setLoadingProjects(true);
    try {
      const res = await apiClient.listProjects(1, 100);
      setProjects(res.items);
      if (selectId) {
        setSelectedProjectId(selectId);
      } else if (res.items.length > 0) {
        setSelectedProjectId((prev) => (prev && res.items.some((p) => p.id === prev) ? prev : res.items[0].id));
      }
    } finally {
      setLoadingProjects(false);
    }
  }, []);

  useEffect(() => {
    void refreshProjects();
  }, [refreshProjects]);

  const selectedProject = projects.find((p) => p.id === selectedProjectId) ?? null;

  return (
    <ProjectCtx.Provider
      value={{
        projects,
        selectedProjectId,
        selectedProject,
        setSelectedProjectId,
        refreshProjects,
        loadingProjects,
      }}
    >
      {children}
    </ProjectCtx.Provider>
  );
}

export function useProject() {
  const ctx = useContext(ProjectCtx);
  if (!ctx) throw new Error("useProject must be used within ProjectProvider");
  return ctx;
}
