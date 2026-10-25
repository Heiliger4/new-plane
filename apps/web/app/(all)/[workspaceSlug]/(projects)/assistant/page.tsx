import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { CEOAssistantRoot } from "@/components/ceo-assistant/root";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import type { Route } from "./+types/page";

function CEOAssistantPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { currentWorkspace } = useWorkspace();
  return (
    <>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - Griffin` : undefined} />
      <CEOAssistantRoot workspaceSlug={workspaceSlug} />
    </>
  );
}

export default observer(CEOAssistantPage);
