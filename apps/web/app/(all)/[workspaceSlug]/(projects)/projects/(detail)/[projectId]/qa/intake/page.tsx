import { observer } from "mobx-react";
// components
import { QaIntake } from "@/components/qa/intake";
import type { Route } from "./+types/page";

function ProjectQaIntakePage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaIntake workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaIntakePage);
