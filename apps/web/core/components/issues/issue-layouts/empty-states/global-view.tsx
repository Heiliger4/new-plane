import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { EmptyStateDetailed } from "@plane/propel/empty-state";
import { EIssuesStoreType, EUserWorkspaceRoles } from "@plane/types";
// hooks
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";

export const GlobalViewEmptyState = observer(function GlobalViewEmptyState() {
  // plane imports
  const { t } = useTranslation();
  // store hooks
  const { workspaceProjectIds } = useProject();
  const { toggleCreateIssueModal, toggleCreateProjectModal } = useCommandPalette();
  const { allowPermissions } = useUserPermissions();
  // derived values
  const hasMemberLevelPermission = allowPermissions(
    [EUserWorkspaceRoles.ADMIN, EUserWorkspaceRoles.MEMBER],
    EUserPermissionsLevel.WORKSPACE
  );
  // only workspace admins create projects
  const canCreateProjects = allowPermissions([EUserWorkspaceRoles.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const { workspaceSlug } = useParams();
  const { canCreateWorkItems } = useFeaturePermissions(workspaceSlug?.toString());

  if (workspaceProjectIds?.length === 0) {
    return (
      <EmptyStateDetailed
        title={t("workspace_projects.empty_state.no_projects.title")}
        description={t("workspace_projects.empty_state.no_projects.description")}
        assetKey="project"
        assetClassName="size-40"
        actions={
          canCreateProjects
            ? [
                {
                  label: t("workspace_projects.empty_state.no_projects.primary_button.text"),
                  onClick: () => {
                    toggleCreateProjectModal(true);
                  },
                  variant: "primary" as const,
                },
              ]
            : []
        }
      />
    );
  }

  return (
    <EmptyStateDetailed
      title={t(`workspace_empty_state.views.title`)}
      description={t(`workspace_empty_state.views.description`)}
      assetKey="project"
      assetClassName="size-40"
      actions={
        hasMemberLevelPermission && canCreateWorkItems
          ? [
              {
                label: t(`workspace_empty_state.views.cta_primary`),
                onClick: () => {
                  toggleCreateIssueModal(true, EIssuesStoreType.PROJECT);
                },
                variant: "primary" as const,
              },
            ]
          : []
      }
    />
  );
});
