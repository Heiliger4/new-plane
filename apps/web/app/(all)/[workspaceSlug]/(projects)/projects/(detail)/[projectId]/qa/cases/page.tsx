import { observer } from "mobx-react";
// components
import { QaTestCases } from "@/components/qa/cases";
import type { Route } from "./+types/page";

function ProjectQaTestCasesPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaTestCases workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaTestCasesPage);
