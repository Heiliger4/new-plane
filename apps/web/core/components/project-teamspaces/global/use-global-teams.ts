import useSWR from "swr";
// plane imports
import type { IGlobalTeam } from "@plane/types";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";

export const globalTeamService = new ProjectTeamspaceService();

export const globalTeamsKey = (workspaceSlug: string) => `GLOBAL_TEAMS_${workspaceSlug}`;

/** The workspace's global teamspaces, shared by the settings page and every teamspace picker. */
export const useGlobalTeams = (workspaceSlug: string | undefined) => {
  const { data, error, isLoading, mutate } = useSWR(workspaceSlug ? globalTeamsKey(workspaceSlug) : null, () =>
    globalTeamService.listGlobalTeams(workspaceSlug as string)
  );
  const teams: IGlobalTeam[] = data?.teams ?? [];
  return {
    teams,
    unassignedMemberIds: data?.unassigned_member_ids ?? [],
    getTeam: (id: string | null | undefined) => (id ? teams.find((team) => team.id === id) : undefined),
    /** the person's department: the global teamspace they belong to */
    getMemberTeam: (userId: string) => teams.find((team) => team.member_ids.includes(userId)),
    isLoading,
    error,
    mutate,
  };
};

/**
 * A project teamspace's members: the project's members (not guests or directors) in its department. The server keeps
 * the stored members in line with this; the dialog that enables a teamspace uses it before the teamspace exists.
 * Undefined while the lists load.
 */
export const useDepartmentMemberIds = (
  workspaceSlug: string,
  projectId: string,
  globalTeamId: string | null | undefined
): string[] | undefined => {
  const {
    project: { getProjectMemberIds },
    workspace: { isDirector },
  } = useMember();
  const { getTeam, isLoading } = useGlobalTeams(globalTeamId ? workspaceSlug : undefined);
  const projectMemberIds = getProjectMemberIds(projectId, false);
  if (!globalTeamId) return [];
  const team = getTeam(globalTeamId);
  if (!projectMemberIds || (!team && isLoading)) return undefined;
  const inDepartment = new Set(team?.member_ids ?? []);
  return projectMemberIds.filter((id) => inDepartment.has(id) && !isDirector(id));
};
