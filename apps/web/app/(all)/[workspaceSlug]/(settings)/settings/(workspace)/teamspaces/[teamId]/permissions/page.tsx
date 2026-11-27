import { observer } from "mobx-react";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { TeamspacePermissions } from "@/components/project-teamspaces/global/teamspace-permissions";
import { useGlobalTeams } from "@/components/project-teamspaces/global/use-global-teams";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { TeamspacesWorkspaceSettingsHeader } from "../../header";
import type { Route } from "./+types/page";

function TeamspacePermissionsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, teamId } = params;
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentWorkspace } = useWorkspace();
  const { getTeam } = useGlobalTeams(workspaceSlug);
  const canView = allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.WORKSPACE);

  if (workspaceUserInfo && !canView) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  const teamName = getTeam(teamId)?.name;
  return (
    <SettingsContentWrapper header={<TeamspacesWorkspaceSettingsHeader current="Permissions" />} hugging>
      <PageHead
        title={currentWorkspace?.name ? `${currentWorkspace.name} - ${teamName ?? "Teamspace"} permissions` : undefined}
      />
      <TeamspacePermissions workspaceSlug={workspaceSlug} teamId={teamId} />
    </SettingsContentWrapper>
  );
}

export default observer(TeamspacePermissionsPage);
