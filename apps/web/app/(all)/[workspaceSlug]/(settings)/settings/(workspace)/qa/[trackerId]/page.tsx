import { observer } from "mobx-react";
import { EUserPermissions, EUserPermissionsLevel, WORKSPACE_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { QaTrackerSettings, useQaTrackers } from "@/components/qa/workspace-settings";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import type { Route } from "./+types/page";
import { QaWorkspaceSettingsHeader } from "../header";

/** Workspace settings → Issue tracker → one tracker (admins). */
function QaTrackerSettingsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, trackerId } = params;
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentWorkspace } = useWorkspace();
  const { t } = useTranslation();
  const { data: trackers } = useQaTrackers(workspaceSlug);
  const tracker = trackers?.find((item) => item.id === trackerId);
  const title = t(WORKSPACE_SETTINGS["qa"].i18n_label);
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);

  if (workspaceUserInfo && !isAdmin) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  return (
    <SettingsContentWrapper
      hugging
      header={<QaWorkspaceSettingsHeader workspaceSlug={workspaceSlug} trackerName={tracker?.name ?? "…"} />}
    >
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - ${tracker?.name ?? title}` : undefined} />
      <div className="flex w-full flex-col gap-y-6">
        <SettingsHeading title={tracker?.name ?? title} description={tracker?.description || undefined} />
        <QaTrackerSettings workspaceSlug={workspaceSlug} trackerId={trackerId} />
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(QaTrackerSettingsPage);
