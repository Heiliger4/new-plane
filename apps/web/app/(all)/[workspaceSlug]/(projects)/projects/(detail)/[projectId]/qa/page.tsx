import { observer } from "mobx-react";
// components
import { QaOverview } from "@/components/qa/overview";
import type { Route } from "./+types/page";

function ProjectQaOverviewPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaOverview workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaOverviewPage);
