import { observer } from "mobx-react";
// components
import { QaRunFormPage } from "@/components/qa/run-form-page";
import type { Route } from "./+types/page";

function ProjectQaEditRunPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, runId } = params;
  return <QaRunFormPage workspaceSlug={workspaceSlug} projectId={projectId} runId={runId} />;
}

export default observer(ProjectQaEditRunPage);
