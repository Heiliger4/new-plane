import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// components
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { EmptyStateDetailed } from "@plane/propel/empty-state";
import { EIssuesStoreType } from "@plane/types";
// hooks
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useUserPermissions } from "@/hooks/store/user";
import { useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";

export const ProjectViewEmptyState = observer(function ProjectViewEmptyState() {
  // store hooks
  const { toggleCreateIssueModal } = useCommandPalette();
  const { allowPermissions } = useUserPermissions();

  // auth
  const { workspaceSlug } = useParams();
  const { canCreateWorkItems } = useFeaturePermissions(workspaceSlug?.toString());
  // people who can't create work items don't get the button
  const isCreatingIssueAllowed =
    canCreateWorkItems &&
    allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.PROJECT);

  return (
    // TODO: Add translation
    <EmptyStateDetailed
      assetKey="work-item"
      title="View work items will appear here"
      description="Work items help you track individual pieces of work. With work items, keep track of what's going on, who is working on it, and what's done."
      actions={
        isCreatingIssueAllowed
          ? [
              {
                label: "New work item",
                onClick: () => {
                  toggleCreateIssueModal(true, EIssuesStoreType.PROJECT_VIEW);
                },
                variant: "primary" as const,
              },
            ]
          : []
      }
    />
  );
});
