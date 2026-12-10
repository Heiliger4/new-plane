import { observer } from "mobx-react";
// components
import { QaTestRuns } from "@/components/qa/runs";
import type { Route } from "./+types/page";

function ProjectQaTestRunsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaTestRuns workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaTestRunsPage);
