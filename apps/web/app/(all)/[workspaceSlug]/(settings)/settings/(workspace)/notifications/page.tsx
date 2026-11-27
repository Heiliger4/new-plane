import { observer } from "mobx-react";
import { EUserPermissions, EUserPermissionsLevel, WORKSPACE_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { WorkspaceNotificationSettings } from "@/components/workspace-notification-settings/root";
import { DeadlineApprovalsSettings } from "@/components/deadlines/deadline-settings";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import type { Route } from "./+types/page";
import { NotificationsWorkspaceSettingsHeader } from "./header";

function NotificationsSettingsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentWorkspace } = useWorkspace();
  const { t } = useTranslation();
  const title = t(WORKSPACE_SETTINGS["notifications"].i18n_label);
  // workspace admins only; the API enforces the same
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);

  if (workspaceUserInfo && !isAdmin) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  return (
    <SettingsContentWrapper header={<NotificationsWorkspaceSettingsHeader />} hugging>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - ${title}` : undefined} />
      <div className="flex w-full flex-col gap-y-6">
        <SettingsHeading
          title={title}
          description="Decide which events send in-app notifications, emails and Telegram messages, and what each member is notified about. Only admins can change these. Changes are recorded in the activity log."
        />
        <DeadlineApprovalsSettings workspaceSlug={workspaceSlug} />
        <WorkspaceNotificationSettings workspaceSlug={workspaceSlug} />
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(NotificationsSettingsPage);
