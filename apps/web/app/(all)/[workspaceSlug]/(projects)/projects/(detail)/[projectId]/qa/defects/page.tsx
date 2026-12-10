import { observer } from "mobx-react";
// components
import { QaDefects } from "@/components/qa/defects";
import type { Route } from "./+types/page";

function ProjectQaDefectsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaDefects workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaDefectsPage);
