import { observer } from "mobx-react";
import { Outlet } from "react-router";
// components
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectPlanDisabledState } from "@/components/project-plan/disabled-state";
// hooks
import { useProject } from "@/hooks/store/use-project";
import type { Route } from "./+types/layout";
import { ProjectPlanHeader } from "./header";

function ProjectPlanLayout({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  const { getProjectById } = useProject();
  const project = getProjectById(projectId);

  return (
    <>
      <AppHeader header={<ProjectPlanHeader />} />
      <ContentWrapper>
        {project && !project.plan_view ? (
          <ProjectPlanDisabledState workspaceSlug={workspaceSlug} projectId={projectId} />
        ) : (
          <Outlet />
        )}
      </ContentWrapper>
    </>
  );
}

export default observer(ProjectPlanLayout);
