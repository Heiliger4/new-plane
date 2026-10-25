import { Outlet } from "react-router";
import { ViewsIcon } from "@plane/propel/icons";
import { ProjectPageHero } from "@/components/branding/project-page-hero";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
// local components
import { ProjectViewsHeader } from "./header";
import { ViewMobileHeader } from "./mobile-header";

export default function ProjectViewsListLayout() {
  return (
    <>
      <AppHeader header={<ProjectViewsHeader />} mobileHeader={<ViewMobileHeader />} />
      <ProjectPageHero title="Views" icon={ViewsIcon} art="lion" />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
