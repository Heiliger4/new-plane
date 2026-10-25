import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { ExecutiveDashboardRoot } from "@/components/executive-dashboard/root";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import type { Route } from "./+types/page";

function ExecutiveDashboardPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { currentWorkspace } = useWorkspace();
  return (
    <>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - Dashboard` : undefined} />
      <ExecutiveDashboardRoot workspaceSlug={workspaceSlug} />
    </>
  );
}

export default observer(ExecutiveDashboardPage);
