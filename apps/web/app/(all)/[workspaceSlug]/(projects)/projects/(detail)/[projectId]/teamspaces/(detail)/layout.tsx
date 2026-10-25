import { Outlet } from "react-router";
// components
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectTeamspaceDetailHeader } from "@/components/project-teamspaces/detail/header";
import { ProjectTeamspaceDetailRoot } from "@/components/project-teamspaces/detail/root";
import type { Route } from "./+types/layout";

export default function ProjectTeamspaceDetailLayout({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, teamspaceId } = params;
  return (
    <>
      <AppHeader header={<ProjectTeamspaceDetailHeader />} />
      <ContentWrapper>
        <ProjectTeamspaceDetailRoot workspaceSlug={workspaceSlug} projectId={projectId} teamspaceId={teamspaceId}>
          <Outlet />
        </ProjectTeamspaceDetailRoot>
      </ContentWrapper>
    </>
  );
}
