import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { ProjectTeamspacesDisabledState } from "@/components/project-teamspaces/disabled-state";
import { ProjectTeamspaceListRoot } from "@/components/project-teamspaces/list/root";
import { ProjectTeamspaceModal } from "@/components/project-teamspaces/teamspace-modal";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import type { Route } from "./+types/page";

function ProjectTeamspacesPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  // store hooks
  const { getProjectById } = useProject();
  // the header and the empty state both open this single modal through the store
  const { isCreateModalOpen, toggleCreateModal } = useProjectTeamspace();
  // derived values
  const project = getProjectById(projectId);
  const pageTitle = project?.name ? `${project.name} - Teamspaces` : undefined;

  if (project && !project.teamspace_view)
    return <ProjectTeamspacesDisabledState workspaceSlug={workspaceSlug} projectId={projectId} />;

  return (
    <>
      <PageHead title={pageTitle} />
      <ProjectTeamspaceModal
        isOpen={isCreateModalOpen}
        onClose={() => toggleCreateModal(false)}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
      />
      <ProjectTeamspaceListRoot
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        onCreate={() => toggleCreateModal(true)}
      />
    </>
  );
}

export default observer(ProjectTeamspacesPage);
