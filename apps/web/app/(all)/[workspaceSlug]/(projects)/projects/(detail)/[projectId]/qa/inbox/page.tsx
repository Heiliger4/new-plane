import { observer } from "mobx-react";
// components
import { QaHelpdeskInbox } from "@/components/qa/helpdesk/inbox";
import type { Route } from "./+types/page";

function ProjectQaInboxPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaHelpdeskInbox workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaInboxPage);
