import { Outlet } from "react-router";
// components
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectReleaseDetailHeader } from "@/components/project-releases/detail/header";
import { ProjectReleaseDetailRoot } from "@/components/project-releases/detail/root";
import type { Route } from "./+types/layout";

export default function ProjectReleaseDetailLayout({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, releaseId } = params;
  return (
    <>
      <AppHeader header={<ProjectReleaseDetailHeader />} />
      <ContentWrapper>
        <ProjectReleaseDetailRoot workspaceSlug={workspaceSlug} projectId={projectId} releaseId={releaseId}>
          <Outlet />
        </ProjectReleaseDetailRoot>
      </ContentWrapper>
    </>
  );
}
