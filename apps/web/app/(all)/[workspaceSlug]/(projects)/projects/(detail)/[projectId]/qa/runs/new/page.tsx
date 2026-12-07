import { observer } from "mobx-react";
// components
import { QaRunFormPage } from "@/components/qa/run-form-page";
import type { Route } from "./+types/page";

function ProjectQaNewRunPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaRunFormPage workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaNewRunPage);
