import type { ReactNode } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { Loader } from "@plane/ui";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectRelease } from "@/hooks/store/use-project-release";
// local imports
import { ProjectReleasesDisabledState } from "../disabled-state";
import { ProjectReleaseTabs } from "./tabs";

type Props = {
  workspaceSlug: string;
  projectId: string;
  releaseId: string;
  children: ReactNode;
};

/** Progress is derived from work item states, so the release is re-read periodically while it is open. */
const RELEASE_REFRESH_INTERVAL = 15000;

export const ProjectReleaseDetailRoot = observer(function ProjectReleaseDetailRoot(props: Props) {
  const { workspaceSlug, projectId, releaseId, children } = props;
  const { getProjectById } = useProject();
  const { fetchRelease, getReleaseById } = useProjectRelease();
  const project = getProjectById(projectId);
  const release = getReleaseById(releaseId);

  const { error } = useSWR(
    project?.release_view ? `PROJECT_RELEASE_${workspaceSlug}_${projectId}_${releaseId}` : null,
    () => fetchRelease(workspaceSlug, projectId, releaseId),
    { refreshInterval: RELEASE_REFRESH_INTERVAL, revalidateOnFocus: true }
  );

  if (project && !project.release_view)
    return <ProjectReleasesDisabledState workspaceSlug={workspaceSlug} projectId={projectId} />;

  if (error && !release)
    return (
      <div className="grid h-full place-items-center p-6 text-center text-13 text-secondary">
        This release doesn&apos;t exist in this project, or you don&apos;t have access to it.
      </div>
    );

  if (!release || release.changelog_html === undefined)
    return (
      <Loader className="space-y-3 p-page-x py-4">
        <Loader.Item height="40px" />
        <Loader.Item height="160px" />
        <Loader.Item height="240px" />
      </Loader>
    );

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <ProjectReleaseTabs />
      <div className="relative h-full min-w-0 flex-1 overflow-hidden">{children}</div>
    </div>
  );
});
