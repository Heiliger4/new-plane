import { observer } from "mobx-react";
// components
import { QaBugPage } from "@/components/qa/bug-page";
import type { Route } from "./+types/page";

function ProjectQaBugPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, bugId } = params;
  return <QaBugPage workspaceSlug={workspaceSlug} projectId={projectId} bugId={bugId} />;
}

export default observer(ProjectQaBugPage);
