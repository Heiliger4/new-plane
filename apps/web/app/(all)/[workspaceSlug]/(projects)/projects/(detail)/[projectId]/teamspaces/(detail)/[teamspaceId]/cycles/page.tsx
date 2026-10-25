import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { TeamspaceCyclesList } from "@/components/project-teamspaces/cycles/list";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import type { Route } from "./+types/page";

function ProjectTeamspaceCyclesPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, teamspaceId } = params;
  const { getTeamspaceById } = useProjectTeamspace();
  const teamspace = getTeamspaceById(teamspaceId);

  return (
    <>
      <PageHead title={teamspace ? `${teamspace.name} - Cycles` : undefined} />
      <TeamspaceCyclesList workspaceSlug={workspaceSlug} projectId={projectId} teamspaceId={teamspaceId} />
    </>
  );
}

export default observer(ProjectTeamspaceCyclesPage);
