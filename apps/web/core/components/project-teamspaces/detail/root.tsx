import { useEffect } from "react";
import type { ReactNode } from "react";
import { observer } from "mobx-react";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { Loader } from "@plane/ui";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
// local imports
import { ProjectTeamspacesDisabledState } from "../disabled-state";
import { ProjectTeamspaceInfoPanel } from "../info-panel/root";
import { ProjectTeamspaceMobileTabs } from "./mobile-tabs";

type Props = {
  workspaceSlug: string;
  projectId: string;
  teamspaceId: string;
  children: ReactNode;
};

/**
 * Loads the teamspace once for every tab, handles the missing / disabled cases and
 * renders the right-hand info panel next to the active tab.
 */
export const ProjectTeamspaceDetailRoot = observer(function ProjectTeamspaceDetailRoot(props: Props) {
  const { workspaceSlug, projectId, teamspaceId, children } = props;
  // store hooks
  const { getProjectById } = useProject();
  const { fetchTeamspace, getTeamspaceById, isInfoPanelOpen, toggleInfoPanel } = useProjectTeamspace();
  // a notification about a comment links here with ?comment=<id>: show the discussion
  const commentId = useSearchParams().get("comment");
  // derived values
  const project = getProjectById(projectId);
  const teamspace = getTeamspaceById(teamspaceId);

  const { error } = useSWR(
    project?.teamspace_view ? `PROJECT_TEAMSPACE_${workspaceSlug}_${projectId}_${teamspaceId}` : null,
    () => fetchTeamspace(workspaceSlug, projectId, teamspaceId),
    { revalidateOnFocus: false }
  );

  useEffect(() => {
    if (commentId) toggleInfoPanel(true);
  }, [commentId, toggleInfoPanel]);

  if (project && !project.teamspace_view)
    return <ProjectTeamspacesDisabledState workspaceSlug={workspaceSlug} projectId={projectId} />;

  if (error)
    return (
      <div className="grid h-full place-items-center p-6 text-center text-13 text-secondary">
        This teamspace doesn&apos;t exist in this project, or you don&apos;t have access to it.
      </div>
    );

  if (!teamspace)
    return (
      <Loader className="space-y-3 p-page-x py-4">
        <Loader.Item height="40px" />
        <Loader.Item height="160px" />
        <Loader.Item height="240px" />
      </Loader>
    );

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <ProjectTeamspaceMobileTabs />
      <div className="flex h-full w-full overflow-hidden">
        <div className="relative h-full min-w-0 flex-1 overflow-hidden">{children}</div>
        {isInfoPanelOpen && (
          <ProjectTeamspaceInfoPanel workspaceSlug={workspaceSlug} projectId={projectId} teamspaceId={teamspaceId} />
        )}
      </div>
    </div>
  );
});
