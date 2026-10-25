import { Outlet } from "react-router";
import { ArchivesAdminOnly } from "@/components/archives/admin-only";
// components
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectArchivesHeader } from "../header";

export default function ProjectArchiveModulesLayout() {
  return (
    <>
      <AppHeader header={<ProjectArchivesHeader activeTab="modules" />} />
      <ContentWrapper>
        <ArchivesAdminOnly>
          <Outlet />
        </ArchivesAdminOnly>
      </ContentWrapper>
    </>
  );
}
