import { Outlet } from "react-router";
import { ArchivesAdminOnly } from "@/components/archives/admin-only";
// components
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectArchivesHeader } from "../header";

export default function ProjectArchiveCyclesLayout() {
  return (
    <>
      <AppHeader header={<ProjectArchivesHeader activeTab="cycles" />} />
      <ContentWrapper>
        <ArchivesAdminOnly>
          <Outlet />
        </ArchivesAdminOnly>
      </ContentWrapper>
    </>
  );
}
