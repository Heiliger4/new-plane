import { Outlet } from "react-router";
// components
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { PortfolioHeader } from "./header";

export default function PortfolioLayout() {
  return (
    <>
      <AppHeader header={<PortfolioHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
