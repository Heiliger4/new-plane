// components
import { Outlet } from "react-router";
import { ArchivesAdminOnly } from "@/components/archives/admin-only";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectsListMobileHeader } from "@/components/projects/mobile-header";
import { ProjectsBaseHeader } from "@/components/project/header";

export default function ProjectListLayout() {
  return (
    <>
      <AppHeader header={<ProjectsBaseHeader />} mobileHeader={<ProjectsListMobileHeader />} />
      <ContentWrapper>
        <ArchivesAdminOnly>
          <Outlet />
        </ArchivesAdminOnly>
      </ContentWrapper>
    </>
  );
}
