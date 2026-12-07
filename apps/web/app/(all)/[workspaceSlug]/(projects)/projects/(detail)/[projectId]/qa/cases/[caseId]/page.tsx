import { observer } from "mobx-react";
// components
import { QaCasePage } from "@/components/qa/case-page";
import type { Route } from "./+types/page";

function ProjectQaCasePage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, caseId } = params;
  return <QaCasePage workspaceSlug={workspaceSlug} projectId={projectId} caseId={caseId} />;
}

export default observer(ProjectQaCasePage);
