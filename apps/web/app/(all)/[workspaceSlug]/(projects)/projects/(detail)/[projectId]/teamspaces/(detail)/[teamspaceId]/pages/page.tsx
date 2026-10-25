import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { TeamspacePagesList } from "@/components/project-teamspaces/pages/list";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import type { Route } from "./+types/page";

function ProjectTeamspacePagesPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, teamspaceId } = params;
  const { getTeamspaceById } = useProjectTeamspace();
  const teamspace = getTeamspaceById(teamspaceId);

  return (
    <>
      <PageHead title={teamspace ? `${teamspace.name} - Pages` : undefined} />
      <TeamspacePagesList workspaceSlug={workspaceSlug} projectId={projectId} teamspaceId={teamspaceId} />
    </>
  );
}

export default observer(ProjectTeamspacePagesPage);
