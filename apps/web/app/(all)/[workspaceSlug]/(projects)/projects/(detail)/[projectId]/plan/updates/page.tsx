import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { PlanUpdatesRoot } from "@/components/project-plan/updates/root";
// hooks
import { useProject } from "@/hooks/store/use-project";
import type { Route } from "./+types/page";

function PlanUpdatesPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  const project = useProject().getProjectById(projectId);
  return (
    <>
      <PageHead title={project?.name ? `${project.name} - Status updates` : undefined} />
      <PlanUpdatesRoot workspaceSlug={workspaceSlug} projectId={projectId} />
    </>
  );
}

export default observer(PlanUpdatesPage);
