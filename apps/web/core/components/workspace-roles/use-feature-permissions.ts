import useSWR, { mutate as globalMutate } from "swr";
// services
import { workspaceRoleService } from "@/services/workspace-role.service";

export const featurePermissionsKey = (workspaceSlug: string) => `MY_FEATURE_PERMISSIONS_${workspaceSlug}`;

/** Re-read everyone's view of their permissions, e.g. after a role or its checkboxes change. */
export const refreshFeaturePermissions = (workspaceSlug: string) => globalMutate(featurePermissionsKey(workspaceSlug));

/**
 * The feature permissions the current user's role grants. Refreshed when the window regains focus,
 * so a change made by an admin reaches open sessions without a reload. The server enforces them too.
 */
export const useFeaturePermissions = (workspaceSlug: string | undefined) => {
  const { data, isLoading } = useSWR(
    workspaceSlug ? featurePermissionsKey(workspaceSlug) : null,
    workspaceSlug ? () => workspaceRoleService.getMyPermissions(workspaceSlug) : null,
    { revalidateOnFocus: true, dedupingInterval: 10_000 }
  );
  return {
    isLoading,
    isLoaded: !!data,
    hasPermission: (key: string) => !!data?.permissions.includes(key),
    // creation rules (the server enforces them); unknown until loaded, so nothing is hidden by mistake
    canCreateWorkItems: data?.can_create_work_items ?? true,
    canMoveWorkItems: data?.can_move_work_items ?? true,
    /** projects whose intake they accept or decline through their teamspace (admins decide every project's) */
    canDecideIntakeVia: (projectId: string | undefined) =>
      !!projectId && !!data?.intake_project_ids?.includes(projectId),
    canCreateProjects: data?.can_create_projects ?? true,
    canCreateWorkspaces: data?.can_create_workspaces ?? true,
  };
};

export const EXECUTIVE_DASHBOARD_PERMISSION = "dashboard.view_executive";
/** the C-Suite's AI assistant; only the C-Suite role holds it */
export const ASSISTANT_PERMISSION = "assistant.use";
export const ANALYTICS_PERMISSION = "analytics.view";
export const ACTIVITY_LOG_PERMISSION = "activity_log.view";
/** documents attached to pages: upload (and remove your own), and remove anyone's */
export const PAGES_UPLOAD_DOCUMENTS_PERMISSION = "pages.upload_documents";
export const PAGES_REMOVE_DOCUMENTS_PERMISSION = "pages.remove_documents";

/** What people see when their teamspace can't create work items. */
export const WORK_ITEM_CREATION_BLOCKED =
  "Your teamspace can't create work items. Ask an admin to allow it in Settings > Teamspaces.";
