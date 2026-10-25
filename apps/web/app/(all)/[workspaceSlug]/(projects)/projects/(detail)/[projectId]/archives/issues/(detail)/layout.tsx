import { Outlet } from "react-router";
import { ArchivesAdminOnly } from "@/components/archives/admin-only";
// components
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ProjectArchivedIssueDetailsHeader } from "./header";

export default function ProjectArchivedIssueDetailLayout() {
  return (
    <>
      <AppHeader header={<ProjectArchivedIssueDetailsHeader />} />
      <ContentWrapper>
        <ArchivesAdminOnly>
          <Outlet />
        </ArchivesAdminOnly>
      </ContentWrapper>
    </>
  );
}
