import { observer } from "mobx-react";
import { EUserPermissions, EUserPermissionsLevel, WORKSPACE_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { QaWorkspaceSettingsForm } from "@/components/qa/workspace-settings";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import type { Route } from "./+types/page";
import { QaWorkspaceSettingsHeader } from "./header";

function QaWorkspaceSettingsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentWorkspace } = useWorkspace();
  const { t } = useTranslation();
  const title = t(WORKSPACE_SETTINGS["qa"].i18n_label);
  // workspace admins only; the API enforces the same
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);

  if (workspaceUserInfo && !isAdmin) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  return (
    <SettingsContentWrapper header={<QaWorkspaceSettingsHeader />}>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - ${title}` : undefined} />
      <div className="flex w-full flex-col gap-y-6">
        <SettingsHeading title={title} description="Open a tracker to set it up." />
        <QaWorkspaceSettingsForm workspaceSlug={workspaceSlug} />
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(QaWorkspaceSettingsPage);
