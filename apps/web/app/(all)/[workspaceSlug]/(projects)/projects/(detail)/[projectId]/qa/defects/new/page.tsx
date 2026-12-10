import { observer } from "mobx-react";
// components
import { QaBugCreatePage } from "@/components/qa/bug-create-page";
import type { Route } from "./+types/page";

function ProjectQaNewBugPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaBugCreatePage workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaNewBugPage);
