// components
import { Outlet } from "react-router";
import { PageIcon } from "@plane/propel/icons";
import { ProjectPageHero } from "@/components/branding/project-page-hero";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
// local components
import { PagesListHeader } from "./header";

export default function ProjectPagesListLayout() {
  return (
    <>
      <AppHeader header={<PagesListHeader />} />
      <ProjectPageHero title="Pages" icon={PageIcon} art="eagle" />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
