import { EUserPermissionsLevel } from "@plane/constants";
import { EUserProjectRoles } from "@plane/types";
import { useUserPermissions } from "@/hooks/store/user";

/** Mirrors the API: members create and edit releases, only admins delete, guests read. */
export const useReleasePermissions = (workspaceSlug: string, projectId: string) => {
  const { allowPermissions } = useUserPermissions();
  return {
    canEdit: allowPermissions(
      [EUserProjectRoles.ADMIN, EUserProjectRoles.MEMBER],
      EUserPermissionsLevel.PROJECT,
      workspaceSlug,
      projectId
    ),
    canDelete: allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId),
  };
};

export const getReleaseErrorMessage = (error: unknown) => {
  if (error && typeof error === "object") {
    const values = Object.values(error as Record<string, unknown>).flat();
    const message = values.find((value) => typeof value === "string");
    if (typeof message === "string") return message;
  }
  return "Something went wrong. Please try again.";
};
