import { useParams } from "next/navigation";
import useSWR from "swr";
// hooks
import { useProjectState } from "@/hooks/store/use-project-state";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";

/**
 * Who may be assigned in a state: its teamspaces' people, plus whoever is assigned already (they stay even if they
 * left). Undefined when the state is everyone's (no teamspaces, or On hold).
 */
export const useStateMemberIds = (
  projectId: string | undefined,
  stateId: string | null | undefined,
  currentIds: string[] = []
): string[] | undefined => {
  const { workspaceSlug } = useParams();
  const { getStateById } = useProjectState();
  const { fetchTeamspaces, getTeamspaceById } = useProjectTeamspace();
  const state = getStateById(stateId ?? undefined);
  const teamIds = state && state.group !== "on_hold" ? (state.team_ids ?? []) : [];
  useSWR(
    workspaceSlug && projectId && teamIds.length ? `PROJECT_TEAMSPACES_${projectId}` : null,
    () => fetchTeamspaces(workspaceSlug.toString(), projectId!),
    { revalidateOnFocus: false }
  );
  if (!teamIds.length) return undefined;
  const ids = new Set(currentIds);
  for (const teamId of teamIds) for (const id of getTeamspaceById(teamId)?.member_ids ?? []) ids.add(id);
  return [...ids];
};
