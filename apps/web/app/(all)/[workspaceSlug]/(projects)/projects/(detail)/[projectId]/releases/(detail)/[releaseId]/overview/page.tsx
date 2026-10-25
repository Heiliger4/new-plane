import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { ProjectReleaseOverviewRoot } from "@/components/project-releases/overview/root";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
import type { Route } from "./+types/page";

function ProjectReleaseOverviewPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, releaseId } = params;
  const { getReleaseById } = useProjectRelease();
  const release = getReleaseById(releaseId);

  return (
    <>
      <PageHead title={release ? `${release.name} - Overview` : undefined} />
      <ProjectReleaseOverviewRoot workspaceSlug={workspaceSlug} projectId={projectId} releaseId={releaseId} />
    </>
  );
}

export default observer(ProjectReleaseOverviewPage);
