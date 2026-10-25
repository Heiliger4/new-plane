import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { ChevronDown, ChevronRight, Rocket } from "lucide-react";
// plane imports
import { PROJECT_RELEASE_STATUSES } from "@plane/constants";
import { Button } from "@plane/propel/button";
import type { TReleaseStatus } from "@plane/types";
import { Loader } from "@plane/ui";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
// local imports
import { useReleasePermissions } from "../helpers";
import { ProjectReleaseListItem } from "./list-item";

type Props = {
  workspaceSlug: string;
  projectId: string;
  onCreate: () => void;
};

/** Releases of a project, grouped by status (Unreleased, Released, Cancelled). */
export const ProjectReleaseListRoot = observer(function ProjectReleaseListRoot(props: Props) {
  const { workspaceSlug, projectId, onCreate } = props;
  const [collapsed, setCollapsed] = useState<Partial<Record<TReleaseStatus, boolean>>>({ cancelled: true });
  // store hooks
  const { fetchReleases, getProjectReleaseIds, getReleaseById } = useProjectRelease();
  const { canEdit } = useReleasePermissions(workspaceSlug, projectId);
  const releaseIds = getProjectReleaseIds(projectId);

  const { error } = useSWR(`PROJECT_RELEASES_${workspaceSlug}_${projectId}`, () =>
    fetchReleases(workspaceSlug, projectId)
  );

  if (error)
    return (
      <div className="grid h-full place-items-center text-13 text-secondary">
        Releases could not be loaded. Please refresh the page.
      </div>
    );

  if (!releaseIds)
    return (
      <Loader className="space-y-2 p-page-x py-4">
        <Loader.Item height="56px" />
        <Loader.Item height="56px" />
        <Loader.Item height="56px" />
      </Loader>
    );

  if (releaseIds.length === 0)
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
        <Rocket className="h-10 w-10 text-tertiary" />
        <h3 className="text-16 font-medium text-primary">No releases yet</h3>
        <p className="max-w-md text-13 text-secondary">
          Create a release to group this project&apos;s work items into a versioned deliverable, track its progress and
          write its changelog.
        </p>
        {canEdit && (
          <Button variant="primary" onClick={onCreate}>
            Create release
          </Button>
        )}
      </div>
    );

  return (
    <div className="h-full overflow-y-auto">
      {PROJECT_RELEASE_STATUSES.map((status) => {
        const ids = releaseIds.filter((id) => getReleaseById(id)?.status === status.key);
        if (ids.length === 0) return null;
        const isCollapsed = !!collapsed[status.key];
        return (
          <section key={status.key}>
            <button
              type="button"
              className="flex w-full items-center gap-2 border-b border-subtle bg-layer-1 px-page-x py-2 text-13 font-medium text-secondary"
              onClick={() => setCollapsed((prev) => ({ ...prev, [status.key]: !isCollapsed }))}
              aria-expanded={!isCollapsed}
            >
              {isCollapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
              {status.label}
              <span className="text-tertiary">{ids.length}</span>
            </button>
            {!isCollapsed &&
              ids.map((releaseId) => (
                <ProjectReleaseListItem
                  key={releaseId}
                  workspaceSlug={workspaceSlug}
                  projectId={projectId}
                  releaseId={releaseId}
                />
              ))}
          </section>
        );
      })}
    </div>
  );
});
