// components
import { Outlet } from "react-router";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ExecutiveDashboardHeader } from "./header";

export default function ExecutiveDashboardLayout() {
  return (
    <>
      <AppHeader header={<ExecutiveDashboardHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
