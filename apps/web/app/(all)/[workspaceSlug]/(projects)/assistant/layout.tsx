// components
import { Outlet } from "react-router";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { CEOAssistantHeader } from "./header";

export default function CEOAssistantLayout() {
  return (
    <>
      <AppHeader header={<CEOAssistantHeader />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
