import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { ProjectPlanRoot } from "@/components/project-plan/plan/root";
// hooks
import { useProject } from "@/hooks/store/use-project";
import type { Route } from "./+types/page";

function ProjectPlanPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  const project = useProject().getProjectById(projectId);
  return (
    <>
      <PageHead title={project?.name ? `${project.name} - Plan` : undefined} />
      <ProjectPlanRoot workspaceSlug={workspaceSlug} projectId={projectId} />
    </>
  );
}

export default observer(ProjectPlanPage);
