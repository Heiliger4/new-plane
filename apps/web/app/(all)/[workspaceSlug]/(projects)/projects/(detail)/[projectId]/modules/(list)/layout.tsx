import { Outlet } from "react-router";
// components
import { ModuleIcon } from "@plane/propel/icons";
import { ProjectPageHero } from "@/components/branding/project-page-hero";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ModulesListHeader } from "./header";
import { ModulesListMobileHeader } from "./mobile-header";

export default function ProjectModulesListLayout() {
  return (
    <>
      <AppHeader header={<ModulesListHeader />} mobileHeader={<ModulesListMobileHeader />} />
      <ProjectPageHero title="Modules" icon={ModuleIcon} art="eagle" />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
