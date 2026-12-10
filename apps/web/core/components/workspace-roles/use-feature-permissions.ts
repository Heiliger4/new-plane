import useSWR, { mutate as globalMutate } from "swr";
import type { TWorkItemPermissions, TWorkItemProperty } from "@plane/types";
// hooks
import { useUser } from "@/hooks/store/user";
// services
import { workspaceRoleService } from "@/services/workspace-role.service";
import {
  teamWorkItemPermissions,
  workItemPermissionsFromFlags,
} from "@/components/project-teamspaces/global/work-item-access";

/** Properties project admins set in their projects whatever their teamspace allows */
const PROJECT_ADMIN_PROPERTIES = new Set<TWorkItemProperty>(["priority", "start_date", "target_date", "estimate"]);

/** The parts of a work item that decide whether it's the person's own (created by or assigned to them) */
export type TOwnableWorkItem = { created_by?: string | null; assignee_ids?: string[] | null } | null | undefined;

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
  const { data: currentUser } = useUser();
  // unknown until loaded, so nothing is hidden by mistake (the server enforces the rules)
  const grid: TWorkItemPermissions = data?.work_item_permissions
    ? teamWorkItemPermissions({
        can_create_work_items: data.can_create_work_items ?? true,
        can_move_work_items: data.can_move_work_items ?? true,
        work_item_permissions: data.work_item_permissions,
      })
    : workItemPermissionsFromFlags(data?.can_create_work_items ?? true, data?.can_move_work_items ?? true);
  const isCreator = (item: TOwnableWorkItem) => !item || !item.created_by || item.created_by === currentUser?.id;
  const whose = (item: TOwnableWorkItem) =>
    isCreator(item) || (!!currentUser?.id && !!item?.assignee_ids?.includes(currentUser.id)) ? "own" : "others";
  return {
    isLoading,
    isLoaded: !!data,
    hasPermission: (key: string) => !!data?.permissions.includes(key),
    // creation rules (the server enforces them); unknown until loaded, so nothing is hidden by mistake
    canCreateWorkItems: data?.can_create_work_items ?? true,
    canMoveWorkItems: grid.move_own || grid.move_others,
    /** edit some work items (their own or others') */
    canEditWorkItems: grid.edit_own || grid.edit_others,
    workItemPermissions: grid,
    /** import from Excel: new work items (into the Backlog) or updates by ID */
    canImportWorkItems: grid.import_create || grid.import_edit_own || grid.import_edit_others,
    /** per work item: their own (created by or assigned to them) or others' */
    canEditWorkItem: (item: TOwnableWorkItem) => grid[`edit_${whose(item)}`],
    canMoveWorkItem: (item: TOwnableWorkItem) => grid[`move_${whose(item)}`],
    /** one property of a work item (its own box on the teamspace's Permissions page) */
    canChangeWorkItemField: (item: TOwnableWorkItem, property: TWorkItemProperty, isProjectAdmin = false) =>
      (isProjectAdmin && PROJECT_ADMIN_PROPERTIES.has(property)) || grid.fields[property][whose(item)],
    /** delete: their own is one they created; project admins delete any when their grid allows deleting at all */
    canDeleteWorkItem: (item: TOwnableWorkItem, isProjectAdmin = false) =>
      isCreator(item) ? grid.delete_own : grid.delete_others || (isProjectAdmin && grid.delete_own),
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
