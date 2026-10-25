import useSWR from "swr";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";

const teamspaceService = new ProjectTeamspaceService();

/**
 * Team metrics shared by the overview and the info panel (one request thanks to the shared SWR key).
 * Keyed on the teamspace version because membership decides which work items belong to the team.
 */
export const useTeamspaceProgress = (workspaceSlug: string, projectId: string, teamspaceId: string) => {
  const { getTeamspaceById } = useProjectTeamspace();
  const version = getTeamspaceById(teamspaceId)?.updated_at;
  const { data, error, mutate } = useSWR(`PROJECT_TEAMSPACE_PROGRESS_${teamspaceId}_${version}`, () =>
    teamspaceService.getProgress(workspaceSlug, projectId, teamspaceId)
  );
  return { progress: data, error, mutate };
};
