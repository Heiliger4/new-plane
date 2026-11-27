// components
import { Outlet } from "react-router";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { ApprovalsHeader } from "./header";

export default function ApprovalsLayout() {
  return (
    <>
      <AppHeader header={<ApprovalsHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
