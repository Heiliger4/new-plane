import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { ProjectTeamspaceOverviewRoot } from "@/components/project-teamspaces/overview/root";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import type { Route } from "./+types/page";

function ProjectTeamspaceOverviewPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, teamspaceId } = params;
  const { getTeamspaceById } = useProjectTeamspace();
  const teamspace = getTeamspaceById(teamspaceId);

  return (
    <>
      <PageHead title={teamspace ? `${teamspace.name} - Overview` : undefined} />
      <ProjectTeamspaceOverviewRoot workspaceSlug={workspaceSlug} projectId={projectId} teamspaceId={teamspaceId} />
    </>
  );
}

export default observer(ProjectTeamspaceOverviewPage);
