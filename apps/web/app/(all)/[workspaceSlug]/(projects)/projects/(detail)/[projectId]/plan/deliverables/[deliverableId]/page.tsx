import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { PlanDeliverableRoot } from "@/components/project-plan/deliverable/root";
// hooks
import { useProject } from "@/hooks/store/use-project";
import type { Route } from "./+types/page";

function PlanDeliverablePage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, deliverableId } = params;
  const project = useProject().getProjectById(projectId);
  return (
    <>
      <PageHead title={project?.name ? `${project.name} - Deliverable` : undefined} />
      <PlanDeliverableRoot workspaceSlug={workspaceSlug} projectId={projectId} deliverableId={deliverableId} />
    </>
  );
}

export default observer(PlanDeliverablePage);
