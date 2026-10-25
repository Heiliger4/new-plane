import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { Loader } from "@plane/ui";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
// local imports
import { useTeamspaceProgress } from "../use-teamspace-progress";
import { TeamspaceRelationsWidget } from "./relations-widget";
import { TeamspaceOverviewSection } from "./section";
import { TeamspaceTeamProgress } from "./team-progress";
import { TeamspaceTreemapWidget } from "./treemap-widget";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string };

const teamspaceService = new ProjectTeamspaceService();

export const ProjectTeamspaceOverviewRoot = observer(function ProjectTeamspaceOverviewRoot(props: Props) {
  const { workspaceSlug, projectId, teamspaceId } = props;
  // store hooks
  const { getTeamspaceById } = useProjectTeamspace();
  const { getProjectById } = useProject();
  // derived values
  const teamspace = getTeamspaceById(teamspaceId);
  const project = getProjectById(projectId);
  const { progress, error: progressError } = useTeamspaceProgress(workspaceSlug, projectId, teamspaceId);
  // membership changes the set of work items, so key the relations on the teamspace version
  const { data: relations } = useSWR(`PROJECT_TEAMSPACE_RELATIONS_${teamspaceId}_${teamspace?.updated_at}`, () =>
    teamspaceService.getRelations(workspaceSlug, projectId, teamspaceId)
  );

  if (!teamspace) return null;
  const workItemHref = (issueId: string) => `/${workspaceSlug}/projects/${projectId}/issues/${issueId}`;

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[1200px] px-page-x pb-6">
        <TeamspaceOverviewSection title="Team's progress">
          {progressError ? (
            <p className="text-13 text-secondary">Team metrics could not be loaded. Please refresh the page.</p>
          ) : progress ? (
            <TeamspaceTeamProgress progress={progress} />
          ) : (
            <Loader className="space-y-3">
              <Loader.Item height="48px" />
              <Loader.Item height="240px" />
            </Loader>
          )}
        </TeamspaceOverviewSection>
        {progress && (
          <TeamspaceOverviewSection title="Work item distribution">
            <TeamspaceTreemapWidget progress={progress} />
          </TeamspaceOverviewSection>
        )}
        <TeamspaceOverviewSection title="Relations">
          {relations ? (
            <TeamspaceRelationsWidget
              relations={relations}
              projectIdentifier={project?.identifier ?? ""}
              workItemHref={workItemHref}
            />
          ) : (
            <Loader className="space-y-2">
              <Loader.Item height="32px" />
              <Loader.Item height="32px" />
            </Loader>
          )}
        </TeamspaceOverviewSection>
      </div>
    </div>
  );
});
