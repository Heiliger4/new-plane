import { Outlet } from "react-router";
// components
import { CycleIcon } from "@plane/propel/icons";
import { ProjectPageHero } from "@/components/branding/project-page-hero";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { CyclesListHeader } from "./header";
import { CyclesListMobileHeader } from "./mobile-header";

export default function ProjectCyclesListLayout() {
  return (
    <>
      <AppHeader header={<CyclesListHeader />} mobileHeader={<CyclesListMobileHeader />} />
      <ProjectPageHero title="Sprint Overview" icon={CycleIcon} art="lion" />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
