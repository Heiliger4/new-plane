import useSWR from "swr";
// services
import { workspaceRoleService } from "@/services/workspace-role.service";

export const workspaceRolesKey = (workspaceSlug: string) => `WORKSPACE_ROLES_${workspaceSlug}`;

/** The workspace's roles, the permission registry and who holds which role. */
export const useWorkspaceRoles = (workspaceSlug: string | undefined) => {
  const { data, mutate, isLoading } = useSWR(
    workspaceSlug ? workspaceRolesKey(workspaceSlug) : null,
    workspaceSlug ? () => workspaceRoleService.list(workspaceSlug) : null,
    { revalidateOnFocus: false }
  );
  return {
    data,
    mutate,
    isLoading,
    /** the role a member holds, by user id */
    getMemberRole: (memberId: string | undefined) => {
      const roleId = memberId ? data?.assignments[memberId] : undefined;
      return data?.roles.find((role) => role.id === roleId);
    },
  };
};
