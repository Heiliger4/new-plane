import { observer } from "mobx-react";
// components
import { QaImport } from "@/components/qa/import";
import type { Route } from "./+types/page";

function ProjectQaImportPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  return <QaImport workspaceSlug={workspaceSlug} projectId={projectId} />;
}

export default observer(ProjectQaImportPage);
