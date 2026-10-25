import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@plane/propel/button";
// components
import { PageHead } from "@/components/core/page-title";
import { SaveTeamspaceViewModal } from "@/components/project-teamspaces/views/save-view-modal";
import { TeamspaceWorkItemsLayoutRoot } from "@/components/project-teamspaces/work-items/root";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import type { Route } from "./+types/page";

function ProjectTeamspaceWorkItemsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, teamspaceId } = params;
  const [isSaveViewOpen, setIsSaveViewOpen] = useState(false);
  const { getTeamspaceById } = useProjectTeamspace();
  const teamspace = getTeamspaceById(teamspaceId);

  return (
    <>
      <PageHead title={teamspace ? `${teamspace.name} - Work items` : undefined} />
      <SaveTeamspaceViewModal
        isOpen={isSaveViewOpen}
        onClose={() => setIsSaveViewOpen(false)}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        teamspaceId={teamspaceId}
      />
      <TeamspaceWorkItemsLayoutRoot
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        teamspaceId={teamspaceId}
        toolbarActions={
          <Button variant="secondary" size="sm" onClick={() => setIsSaveViewOpen(true)}>
            Save view
          </Button>
        }
      />
    </>
  );
}

export default observer(ProjectTeamspaceWorkItemsPage);
