import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { WorkspaceKPIRoot } from "@/components/kpi/root";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import type { Route } from "./+types/page";

function WorkspaceKPIPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { currentWorkspace } = useWorkspace();

  return (
    <>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - Engineering KPIs` : undefined} />
      <WorkspaceKPIRoot workspaceSlug={workspaceSlug} />
    </>
  );
}

export default observer(WorkspaceKPIPage);
