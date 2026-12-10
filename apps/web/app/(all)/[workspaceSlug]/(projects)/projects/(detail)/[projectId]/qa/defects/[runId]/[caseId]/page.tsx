import { observer } from "mobx-react";
// components
import { QaDefectPage } from "@/components/qa/defect-page";
import type { Route } from "./+types/page";

function ProjectQaDefectPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, runId, caseId } = params;
  return <QaDefectPage workspaceSlug={workspaceSlug} projectId={projectId} runId={runId} caseId={caseId} />;
}

export default observer(ProjectQaDefectPage);
