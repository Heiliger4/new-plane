import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { ProjectReleaseChangelogRoot } from "@/components/project-releases/changelog/root";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
import type { Route } from "./+types/page";

function ProjectReleaseChangelogPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, releaseId } = params;
  const { getReleaseById } = useProjectRelease();
  const release = getReleaseById(releaseId);

  return (
    <>
      <PageHead title={release ? `${release.name} - Changelog` : undefined} />
      <ProjectReleaseChangelogRoot workspaceSlug={workspaceSlug} projectId={projectId} releaseId={releaseId} />
    </>
  );
}

export default observer(ProjectReleaseChangelogPage);
