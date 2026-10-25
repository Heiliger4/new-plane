import { observer } from "mobx-react";
import { WORKSPACE_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { WorkspaceActivityLog } from "@/components/activity-log/root";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { ACTIVITY_LOG_PERMISSION, useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
// local imports
import type { Route } from "./+types/page";
import { ActivityLogWorkspaceSettingsHeader } from "./header";

function ActivityLogSettingsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { currentWorkspace } = useWorkspace();
  const { t } = useTranslation();
  const { isLoaded, hasPermission } = useFeaturePermissions(workspaceSlug);
  const title = t(WORKSPACE_SETTINGS["activity-log"].i18n_label);

  if (isLoaded && !hasPermission(ACTIVITY_LOG_PERMISSION)) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  return (
    <SettingsContentWrapper header={<ActivityLogWorkspaceSettingsHeader />} hugging>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - ${title}` : undefined} />
      <div className="flex w-full flex-col gap-y-6">
        <SettingsHeading
          title={title}
          description="Everything that changed in this workspace over the last six months: who did what, where and when."
        />
        <WorkspaceActivityLog workspaceSlug={workspaceSlug} />
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(ActivityLogSettingsPage);
