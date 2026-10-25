import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { TeamspaceViewsList } from "@/components/project-teamspaces/views/list";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import type { Route } from "./+types/page";

function ProjectTeamspaceViewsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, teamspaceId } = params;
  const { getTeamspaceById } = useProjectTeamspace();
  const teamspace = getTeamspaceById(teamspaceId);

  return (
    <>
      <PageHead title={teamspace ? `${teamspace.name} - Views` : undefined} />
      <TeamspaceViewsList workspaceSlug={workspaceSlug} projectId={projectId} teamspaceId={teamspaceId} />
    </>
  );
}

export default observer(ProjectTeamspaceViewsPage);
