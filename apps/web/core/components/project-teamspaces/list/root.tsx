import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TeamsIcon } from "@plane/propel/icons";
import { EUserProjectRoles } from "@plane/types";
import { Loader } from "@plane/ui";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { ProjectTeamspaceListItem } from "./list-item";

type Props = {
  workspaceSlug: string;
  projectId: string;
  onCreate: () => void;
};

export const ProjectTeamspaceListRoot = observer(function ProjectTeamspaceListRoot(props: Props) {
  const { workspaceSlug, projectId, onCreate } = props;
  // store hooks
  const { fetchTeamspaces, getProjectTeamspaceIds, getTeamspaceById, searchQuery } = useProjectTeamspace();
  const { allowPermissions } = useUserPermissions();
  // derived values
  const isAdmin = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const teamspaceIds = getProjectTeamspaceIds(projectId);
  const query = searchQuery.trim().toLowerCase();
  const filteredIds = query
    ? teamspaceIds?.filter((id) => getTeamspaceById(id)?.name.toLowerCase().includes(query))
    : teamspaceIds;

  const { error } = useSWR(`PROJECT_TEAMSPACES_${workspaceSlug}_${projectId}`, () =>
    fetchTeamspaces(workspaceSlug, projectId)
  );

  if (error)
    return (
      <div className="grid h-full place-items-center text-13 text-secondary">
        Teamspaces could not be loaded. Please refresh the page.
      </div>
    );

  if (!teamspaceIds)
    return (
      <Loader className="space-y-2 p-page-x py-4">
        <Loader.Item height="56px" />
        <Loader.Item height="56px" />
        <Loader.Item height="56px" />
      </Loader>
    );

  if (teamspaceIds.length === 0)
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
        <TeamsIcon className="h-10 w-10 text-tertiary" />
        <h3 className="text-16 font-medium text-primary">No teamspaces yet</h3>
        <p className="max-w-md text-13 text-secondary">
          Enable one of the workspace&apos;s teamspaces, like Frontend or Backend, to group its people in this project
          under a lead and follow their work items, cycles and pages in one place.
        </p>
        {isAdmin && (
          <Button variant="primary" onClick={onCreate}>
            Enable teamspace
          </Button>
        )}
      </div>
    );

  if (filteredIds?.length === 0)
    return (
      <div className="grid h-full place-items-center text-13 text-secondary">No teamspaces match your search.</div>
    );

  return (
    <div className="h-full overflow-y-auto">
      {(filteredIds ?? []).map((teamspaceId) => (
        <ProjectTeamspaceListItem
          key={teamspaceId}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          teamspaceId={teamspaceId}
          isAdmin={isAdmin}
        />
      ))}
    </div>
  );
});
