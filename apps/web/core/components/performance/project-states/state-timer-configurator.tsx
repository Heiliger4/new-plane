import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Timer } from "lucide-react";
// plane imports
import { EIconSize } from "@plane/constants";
import { StateGroupIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Loader, ToggleSwitch } from "@plane/ui";
// hooks
import { usePerformance } from "@/hooks/store/use-performance";
import { useProjectState } from "@/hooks/store/use-project-state";
// local imports
import { getErrorMessage } from "../utils";

type Props = {
  workspaceSlug: string;
  projectId: string;
};

type TFlag = "is_timer_start" | "is_timer_stop";

/**
 * Per-state toggles for the automatic work item timer. Only one state may start and one may stop it,
 * so switching a flag on moves it away from whichever state held it before.
 */
export const StateTimerConfigurator = observer(function StateTimerConfigurator(props: Props) {
  const { workspaceSlug, projectId } = props;
  // states
  const [pendingKey, setPendingKey] = useState<string | null>(null);
  // store hooks
  const { stateTimerMap, fetchStateTimers, updateStateTimer } = usePerformance();
  const { getProjectStates } = useProjectState();
  // derived values
  const timers = stateTimerMap[projectId];
  const projectStates = getProjectStates(projectId);
  const canEdit = !!timers?.can_edit;
  const flagsByState = new Map((timers?.states ?? []).map((flag) => [flag.state_id, flag]));
  const hasStart = timers?.states.some((flag) => flag.is_timer_start);
  const hasStop = timers?.states.some((flag) => flag.is_timer_stop);

  const { error } = useSWR(`PROJECT_STATE_TIMERS_${workspaceSlug}_${projectId}`, () =>
    fetchStateTimers(workspaceSlug, projectId)
  );

  const handleToggle = async (stateId: string, flag: TFlag, value: boolean) => {
    setPendingKey(`${stateId}_${flag}`);
    try {
      await updateStateTimer(workspaceSlug, projectId, stateId, { [flag]: value });
    } catch (err) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Timer not updated",
        message: getErrorMessage(err, "The timer setting could not be saved. Please try again."),
      });
    } finally {
      setPendingKey(null);
    }
  };

  return (
    <div className="mt-10 border-t border-subtle pt-6">
      <div className="flex items-start gap-3">
        <Timer className="mt-0.5 h-4 w-4 shrink-0 text-secondary" />
        <div>
          <h4 className="text-14 font-medium text-primary">Automatic time tracking</h4>
          <p className="mt-1 text-13 text-secondary">
            Moving a work item into the start state starts its timer; moving it into the stop state stops it. Only one
            state can start and one can stop the timer.
            {(!hasStart || !hasStop) &&
              " Until both are set, Started states start the timer and Completed or Cancelled states stop it."}
          </p>
          {!canEdit && timers && (
            <p className="mt-1 text-12 text-tertiary">Only project leads, team leads and admins can change these.</p>
          )}
        </div>
      </div>

      {error ? (
        <p className="mt-4 text-13 text-danger-primary">Timer settings could not be loaded. Please refresh the page.</p>
      ) : !timers || !projectStates ? (
        <Loader className="mt-4 space-y-2">
          <Loader.Item height="40px" />
          <Loader.Item height="40px" />
        </Loader>
      ) : (
        <div className="mt-4 overflow-hidden rounded-sm border border-subtle">
          <div className="grid grid-cols-[1fr_96px_96px] bg-layer-1 px-3.5 py-2 text-12 font-medium text-tertiary">
            <span>State</span>
            <span className="text-center">Starts timer</span>
            <span className="text-center">Stops timer</span>
          </div>
          {projectStates.map((state) => {
            const flag = flagsByState.get(state.id);
            const isStart = !!flag?.is_timer_start;
            const isStop = !!flag?.is_timer_stop;
            return (
              <div
                key={state.id}
                className="grid grid-cols-[1fr_96px_96px] items-center border-t border-subtle px-3.5 py-2.5"
              >
                <div className="flex min-w-0 items-center gap-2">
                  <StateGroupIcon stateGroup={state.group} color={state.color} size={EIconSize.LG} />
                  <span className="truncate text-13 text-primary">{state.name}</span>
                </div>
                <div className="flex justify-center">
                  <ToggleSwitch
                    value={isStart}
                    onChange={() => handleToggle(state.id, "is_timer_start", !isStart)}
                    disabled={!canEdit || isStop || pendingKey !== null}
                    size="sm"
                  />
                </div>
                <div className="flex justify-center">
                  <ToggleSwitch
                    value={isStop}
                    onChange={() => handleToggle(state.id, "is_timer_stop", !isStop)}
                    disabled={!canEdit || isStart || pendingKey !== null}
                    size="sm"
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
});
