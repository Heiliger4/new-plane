import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { TeamspaceCycleDetail } from "@/components/project-teamspaces/cycles/detail";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import type { Route } from "./+types/page";

function ProjectTeamspaceCyclePage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, teamspaceId, teamCycleId } = params;
  const { getTeamspaceById } = useProjectTeamspace();
  const teamspace = getTeamspaceById(teamspaceId);

  return (
    <>
      <PageHead title={teamspace ? `${teamspace.name} - Cycle` : undefined} />
      <TeamspaceCycleDetail
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        teamspaceId={teamspaceId}
        cycleId={teamCycleId}
      />
    </>
  );
}

export default observer(ProjectTeamspaceCyclePage);
