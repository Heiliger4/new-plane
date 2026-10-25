import { Outlet } from "react-router";
// components
import { Rocket } from "lucide-react";
import { ProjectPageHero } from "@/components/branding/project-page-hero";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectReleasesListHeader } from "./header";

export default function ProjectReleasesListLayout() {
  return (
    <>
      <AppHeader header={<ProjectReleasesListHeader />} />
      <ProjectPageHero title="Releases" icon={Rocket} art="eagle" />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
