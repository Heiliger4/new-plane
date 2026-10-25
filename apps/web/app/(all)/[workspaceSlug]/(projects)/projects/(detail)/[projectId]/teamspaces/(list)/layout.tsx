import { Outlet } from "react-router";
// components
import { TeamsIcon } from "@plane/propel/icons";
import { ProjectPageHero } from "@/components/branding/project-page-hero";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectTeamspacesListHeader } from "./header";

export default function ProjectTeamspacesListLayout() {
  return (
    <>
      <AppHeader header={<ProjectTeamspacesListHeader />} />
      <ProjectPageHero title="Teamspaces" icon={TeamsIcon} art="lion" />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
