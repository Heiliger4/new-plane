// components
import { Outlet } from "react-router";
import { WorkItemsIcon } from "@plane/propel/icons";
import { ProjectPageHero } from "@/components/branding/project-page-hero";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectIssuesHeader } from "./header";
import { ProjectIssuesMobileHeader } from "./mobile-header";

export default function ProjectIssuesLayout() {
  return (
    <>
      <AppHeader header={<ProjectIssuesHeader />} mobileHeader={<ProjectIssuesMobileHeader />} />
      <ProjectPageHero title="Work items" icon={WorkItemsIcon} art="eagle" />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
