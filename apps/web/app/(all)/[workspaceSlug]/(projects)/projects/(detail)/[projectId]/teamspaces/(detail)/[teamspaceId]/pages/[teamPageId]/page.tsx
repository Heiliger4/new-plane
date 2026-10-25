import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { TeamspacePageEditor } from "@/components/project-teamspaces/pages/editor";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import type { Route } from "./+types/page";

function ProjectTeamspacePageDetail({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, teamspaceId, teamPageId } = params;
  const { teamPageMap } = useProjectTeamspace();
  const page = teamPageMap[teamPageId];

  return (
    <>
      <PageHead title={page ? page.name || "Untitled" : undefined} />
      <TeamspacePageEditor
        key={teamPageId}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        teamspaceId={teamspaceId}
        pageId={teamPageId}
      />
    </>
  );
}

export default observer(ProjectTeamspacePageDetail);
