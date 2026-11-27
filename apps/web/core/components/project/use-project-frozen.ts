// hooks
import { useProject } from "@/hooks/store/use-project";

/** Whether a project is on hold: nothing in it can be changed (the server refuses; the app hides the controls) */
export const useIsProjectFrozen = (projectId: string | undefined | null) => {
  const { getProjectById } = useProject();
  return !!projectId && getProjectById(projectId)?.status === "on_hold";
};
