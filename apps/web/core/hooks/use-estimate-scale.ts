import useSWR from "swr";
import type { IEstimateScale, TStateGroups } from "@plane/types";
// services
import { estimateScaleService } from "@/services/estimate-scale.service";

export const estimateScaleKey = (workspaceSlug: string) => `ESTIMATE_SCALE_${workspaceSlug}`;

/** Once work starts a work item's estimate is locked; only workspace admins can still change it. */
const LOCKED_STATE_GROUPS = new Set<TStateGroups>(["started", "on_hold", "completed", "cancelled"]);

/** Whether the user may set a work item's estimate in a project, given the work item's state group. */
export const canSetEstimate = (
  scale: IEstimateScale | undefined,
  projectId: string | null | undefined,
  stateGroup?: TStateGroups | null
): boolean => {
  if (!scale || !projectId) return false;
  if (scale.can_estimate_all) return true;
  if (!scale.can_estimate_project_ids.includes(projectId)) return false;
  return !stateGroup || !LOCKED_STATE_GROUPS.has(stateGroup);
};

/** The workspace estimate scale every project follows, and who may set estimates. */
export const useEstimateScale = (workspaceSlug: string | undefined) => {
  const { data, error, isLoading, mutate } = useSWR(
    workspaceSlug ? estimateScaleKey(workspaceSlug) : null,
    workspaceSlug ? () => estimateScaleService.getScale(workspaceSlug) : null,
    { revalidateOnFocus: false }
  );
  return {
    scale: data,
    error,
    isLoading,
    mutate,
    canSetEstimate: (projectId: string | null | undefined, stateGroup?: TStateGroups | null) =>
      canSetEstimate(data, projectId, stateGroup),
  };
};
