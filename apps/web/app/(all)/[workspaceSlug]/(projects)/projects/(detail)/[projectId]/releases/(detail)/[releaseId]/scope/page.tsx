import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { ProjectReleaseScopeRoot } from "@/components/project-releases/scope/root";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
import type { Route } from "./+types/page";

function ProjectReleaseScopePage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, releaseId } = params;
  const { getReleaseById } = useProjectRelease();
  const release = getReleaseById(releaseId);

  return (
    <>
      <PageHead title={release ? `${release.name} - Scope` : undefined} />
      <ProjectReleaseScopeRoot workspaceSlug={workspaceSlug} projectId={projectId} releaseId={releaseId} />
    </>
  );
}

export default observer(ProjectReleaseScopePage);
