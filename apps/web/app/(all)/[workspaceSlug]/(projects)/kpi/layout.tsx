// components
import { Outlet } from "react-router";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { WorkspaceKPIHeader } from "./header";

export default function WorkspaceKPILayout() {
  return (
    <>
      <AppHeader header={<WorkspaceKPIHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
