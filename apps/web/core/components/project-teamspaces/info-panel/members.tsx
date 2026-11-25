import { observer } from "mobx-react";
import { sortBy } from "lodash-es";
import { Avatar } from "@plane/ui";
import { getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
// local imports
import { useGlobalTeams } from "../global/use-global-teams";
import { TeamspaceMembersNote } from "../members-note";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string };

/**
 * The teamspace's members: the project's people in its department, kept in sync by the server. Nobody is added or
 * removed here; the lead (picked in Properties) wears a badge.
 */
export const ProjectTeamspaceMembers = observer(function ProjectTeamspaceMembers(props: Props) {
  const { workspaceSlug, projectId, teamspaceId } = props;
  const { getTeamspaceById } = useProjectTeamspace();
  const {
    getUserDetails,
    workspace: { isDirector },
  } = useMember();
  const teamspace = getTeamspaceById(teamspaceId);
  const { getTeam } = useGlobalTeams(teamspace?.global_team_id ? workspaceSlug : undefined);
  if (!teamspace) return null;
  const memberIds = teamspace.member_ids.filter((id) => !isDirector(id));
  // the leads first, then everyone else by name
  const sortedIds = sortBy(memberIds, [
    (id) => !teamspace.lead_ids.includes(id),
    (id) => getUserDetails(id)?.display_name?.toLowerCase() ?? "",
  ]);

  return (
    <section className="space-y-3">
      <h4 className="text-13 font-medium text-primary">Members ({memberIds.length})</h4>
      <TeamspaceMembersNote
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        departmentName={getTeam(teamspace.global_team_id)?.name ?? teamspace.name}
        memberIds={memberIds}
      />
      <ul className="space-y-1">
        {sortedIds.map((memberId) => {
          const member = getUserDetails(memberId);
          return (
            <li key={memberId} className="flex items-center gap-2 rounded-md px-1 py-1.5 hover:bg-layer-1">
              <Avatar src={getFileURL(member?.avatar_url ?? "")} name={member?.display_name} size="md" />
              <span className="min-w-0 flex-1 truncate text-13 text-primary">{member?.display_name ?? "Member"}</span>
              {teamspace.lead_ids.includes(memberId) ? (
                <span className="rounded-sm bg-accent-primary/10 px-1.5 py-0.5 text-11 font-medium text-accent-primary">
                  Lead
                </span>
              ) : (
                <span className="text-11 text-tertiary">Member</span>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
});
