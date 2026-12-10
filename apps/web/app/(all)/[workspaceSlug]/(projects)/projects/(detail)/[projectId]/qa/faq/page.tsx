import { observer } from "mobx-react";
// components
import { QaHelpdeskFaq } from "@/components/qa/helpdesk/faq";
import type { Route } from "./+types/page";

function ProjectQaFaqPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaHelpdeskFaq workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaFaqPage);
