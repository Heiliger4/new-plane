import { useEffect } from "react";
import { runInAction } from "mobx";
import useSWR from "swr";
// hooks
import { useProject } from "@/hooks/store/use-project";
// local imports
import { teamStateLabels as labels } from "./board-label-map";
import { workflowService, workflowSettingsKey } from "./helpers";

/** While a teamspace's work items are open, its columns use its own names for the states. */
export function useTeamBoardLabels(workspaceSlug: string, projectId: string, teamspaceId: string) {
  const { getProjectById } = useProject();
  const enabled = !!getProjectById(projectId)?.workflow_view;
  const { data } = useSWR(enabled ? workflowSettingsKey(projectId) : null, () =>
    workflowService.settings(workspaceSlug, projectId)
  );

  useEffect(() => {
    runInAction(() => {
      labels.clear();
      for (const row of data?.labels ?? []) if (row.team_id === teamspaceId) labels.set(row.state_id, row.label);
    });
    return () => runInAction(() => labels.clear());
  }, [data, teamspaceId]);
}
