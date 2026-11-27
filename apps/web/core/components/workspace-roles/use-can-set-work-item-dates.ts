import { EUserPermissions } from "@plane/constants";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { useFeaturePermissions } from "./use-feature-permissions";

/**
 * Admin of the project (workspace admins count as one). Only they set a work item's modules and releases.
 * The server enforces it too. Use it inside an observer.
 */
export const useIsProjectAdmin = (workspaceSlug: string | undefined, projectId: string | undefined | null) => {
  const { getProjectRoleByWorkspaceSlugAndProjectId } = useUserPermissions();
  const projectRole =
    workspaceSlug && projectId ? getProjectRoleByWorkspaceSlugAndProjectId(workspaceSlug, projectId) : undefined;
  return Number(projectRole) === EUserPermissions.ADMIN;
};

/**
 * Start and due dates, the estimate and the priority: whoever may edit work items, and project admins in their
 * projects whatever their teamspace allows. The server enforces it too. Use it inside an observer.
 */
export const useCanSetWorkItemDates = (workspaceSlug: string | undefined, projectId: string | undefined | null) => {
  const { workItemPermissions } = useFeaturePermissions(workspaceSlug);
  const { start_date: start, target_date: due } = workItemPermissions.fields;
  const canEditDates = start.own || start.others || due.own || due.others;
  const isProjectAdmin = useIsProjectAdmin(workspaceSlug, projectId);
  return canEditDates || isProjectAdmin;
};
