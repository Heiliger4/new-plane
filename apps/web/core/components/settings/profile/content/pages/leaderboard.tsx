import { observer } from "mobx-react";
// plane imports
import { EUserPermissions } from "@plane/constants";
// components
import { WorkspaceKPIRoot } from "@/components/kpi/root";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserSettings } from "@/hooks/store/user";

/**
 * The KPI leaderboard and scorecards, in settings: for the workspace you're in (or your last one when settings are
 * opened outside a workspace). Members see their own scores; leads, directors and admins see everyone's.
 */
export const LeaderboardProfileSettings = observer(function LeaderboardProfileSettings() {
  const { currentWorkspace, getWorkspaceBySlug } = useWorkspace();
  const { data: settings } = useUserSettings();
  const workspaceSlug =
    currentWorkspace?.slug ??
    settings?.workspace?.last_workspace_slug ??
    settings?.workspace?.fallback_workspace_slug ??
    undefined;

  if (!workspaceSlug) return <p className="text-13 text-tertiary">Join a workspace to see its leaderboard.</p>;

  // the workspace list carries your role in each workspace, also outside a workspace
  if (getWorkspaceBySlug(workspaceSlug)?.role === EUserPermissions.GUEST)
    return <p className="text-13 text-tertiary">The leaderboard isn&apos;t available to guests.</p>;

  return (
    <div className="-mx-page-x -my-5">
      <WorkspaceKPIRoot workspaceSlug={workspaceSlug} />
    </div>
  );
});
