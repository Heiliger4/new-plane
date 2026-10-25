import React from "react";
import AnalyticsWrapper from "../analytics-wrapper";
import TotalInsights from "../total-insights";
import ActiveProjects from "./active-projects";
import ProjectInsights from "./project-insights";
import { WorkspacePulse } from "./pulse";

function Overview() {
  return (
    <AnalyticsWrapper i18nTitle="common.overview">
      <div className="flex flex-col gap-6">
        <TotalInsights analyticsType="overview" />
        <WorkspacePulse />
        <div className="grid grid-cols-1 gap-6 md:grid-cols-5">
          <ProjectInsights />
          <ActiveProjects />
        </div>
      </div>
    </AnalyticsWrapper>
  );
}

export { Overview };
