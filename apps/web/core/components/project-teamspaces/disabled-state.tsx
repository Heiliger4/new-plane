import { observer } from "mobx-react";
import { EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TeamsIcon } from "@plane/propel/icons";
import { EUserProjectRoles } from "@plane/types";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";

type Props = { workspaceSlug: string; projectId: string };

export const ProjectTeamspacesDisabledState = observer(function ProjectTeamspacesDisabledState(props: Props) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT);

  return (
    <div className="flex h-full w-full flex-col items-center justify-center gap-3 p-6 text-center">
      <TeamsIcon className="h-10 w-10 text-tertiary" />
      <h3 className="text-16 font-medium text-primary">Teamspaces are turned off for this project</h3>
      <p className="max-w-md text-13 text-secondary">
        Turn on Teamspaces in the project features to group members into teams and track each team&apos;s work.
      </p>
      <Button
        variant="primary"
        disabled={!isAdmin}
        onClick={() => router.push(`/${workspaceSlug}/settings/projects/${projectId}/features/teamspaces`)}
      >
        Go to project features
      </Button>
    </div>
  );
});
