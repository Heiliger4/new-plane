import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ArrowLeft } from "lucide-react";
// components
import { PageHead } from "@/components/core/page-title";
import { TeamspaceWorkItemsLayoutRoot } from "@/components/project-teamspaces/work-items/root";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import type { Route } from "./+types/page";

function ProjectTeamspaceViewPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, teamspaceId, viewId } = params;
  const { teamViewMap, fetchTeamView } = useProjectTeamspace();
  const { error } = useSWR(`PROJECT_TEAMSPACE_VIEW_${viewId}`, () =>
    fetchTeamView(workspaceSlug, projectId, teamspaceId, viewId)
  );
  const view = teamViewMap[viewId];

  if (error)
    return <div className="grid h-full place-items-center text-13 text-secondary">This view could not be loaded.</div>;

  return (
    <>
      <PageHead title={view?.name} />
      <TeamspaceWorkItemsLayoutRoot
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        teamspaceId={teamspaceId}
        viewId={viewId}
        toolbarActions={
          <Link
            href={`/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}/views`}
            className="mr-auto flex items-center gap-1 text-13 text-secondary hover:text-primary"
          >
            <ArrowLeft className="h-3 w-3" />
            {view?.name ?? "View"}
          </Link>
        }
      />
    </>
  );
}

export default observer(ProjectTeamspaceViewPage);
