import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { ProjectReleasesDisabledState } from "@/components/project-releases/disabled-state";
import { ProjectReleaseListRoot } from "@/components/project-releases/list/root";
import { ProjectReleaseModal } from "@/components/project-releases/release-modal";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectRelease } from "@/hooks/store/use-project-release";
import type { Route } from "./+types/page";

function ProjectReleasesPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  const { getProjectById } = useProject();
  // the header and the empty state both open this single modal through the store
  const { isCreateModalOpen, toggleCreateModal } = useProjectRelease();
  const project = getProjectById(projectId);
  const pageTitle = project?.name ? `${project.name} - Releases` : undefined;

  if (project && !project.release_view)
    return <ProjectReleasesDisabledState workspaceSlug={workspaceSlug} projectId={projectId} />;

  return (
    <>
      <PageHead title={pageTitle} />
      <ProjectReleaseModal
        isOpen={isCreateModalOpen}
        onClose={() => toggleCreateModal(false)}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
      />
      <ProjectReleaseListRoot
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        onCreate={() => toggleCreateModal(true)}
      />
    </>
  );
}

export default observer(ProjectReleasesPage);
