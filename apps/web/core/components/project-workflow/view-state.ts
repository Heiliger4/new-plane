import { observable, runInAction } from "mobx";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";

/** Projects whose work items page shows the Workflow layout; remembered in this browser */
const KEY = "workflow_layout_projects";

const read = (): string[] => {
  try {
    const value = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(value) ? value.map(String) : [];
  } catch {
    return [];
  }
};

const projects = observable.set<string>(typeof window === "undefined" ? [] : read());

export const isWorkflowLayout = (projectId: string | undefined) => !!projectId && projects.has(projectId);

export function setWorkflowLayout(projectId: string, on: boolean) {
  runInAction(() => (on ? projects.add(projectId) : projects.delete(projectId)));
  try {
    localStorage.setItem(KEY, JSON.stringify([...projects]));
  } catch {
    // private mode: the choice lasts for this visit only
  }
}

/** The project's Workflow is on and the person isn't a guest (guests never see it). */
export const useWorkflowVisible = (workspaceSlug: string | undefined, projectId: string | undefined) => {
  const { getProjectById } = useProject();
  const { allowPermissions } = useUserPermissions();
  return (
    !!projectId &&
    !!getProjectById(projectId)?.workflow_view &&
    allowPermissions(
      [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
      EUserPermissionsLevel.PROJECT,
      workspaceSlug,
      projectId
    )
  );
};
