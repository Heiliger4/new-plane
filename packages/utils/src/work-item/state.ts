// plane imports
import type { TDraggableData } from "@plane/constants";
import { STATE_GROUPS } from "@plane/constants";
import type { IState, IStateResponse, TStateGroups } from "@plane/types";

export const orderStateGroups = (unorderedStateGroups: IStateResponse | undefined): IStateResponse | undefined => {
  if (!unorderedStateGroups) return undefined;
  return Object.assign(
    { backlog: [], unstarted: [], started: [], on_hold: [], completed: [], cancelled: [] },
    unorderedStateGroups
  );
};

/**
 * Every state group in a project's order: the groups it saved first, then any it doesn't list (an empty or older
 * order) in the standard order.
 */
export const getOrderedStateGroups = (groupOrder?: readonly string[] | null): TStateGroups[] => {
  const standard = Object.keys(STATE_GROUPS) as TStateGroups[];
  const saved = (groupOrder ?? []).filter((group): group is TStateGroups => standard.includes(group as TStateGroups));
  return [...new Set([...saved, ...standard])];
};

export const sortStates = (states: IState[], groupOrder?: readonly string[] | null) => {
  if (!states || states.length === 0) return;
  const groups = getOrderedStateGroups(groupOrder);

  return states.toSorted((stateA, stateB) => {
    if (stateA.group === stateB.group) {
      return stateA.sequence - stateB.sequence;
    }
    return groups.indexOf(stateA.group) - groups.indexOf(stateB.group);
  });
};

export const getCurrentStateSequence = (
  groupSates: IState[],
  destinationData: TDraggableData,
  edge: string | undefined
) => {
  const defaultSequence = 65535;
  if (!edge) return defaultSequence;

  const currentStateIndex = groupSates.findIndex((state) => state.id === destinationData.id);
  const currentStateSequence = groupSates[currentStateIndex]?.sequence || undefined;

  if (!currentStateSequence) return defaultSequence;

  if (edge === "top") {
    const prevStateSequence = groupSates[currentStateIndex - 1]?.sequence || undefined;

    if (prevStateSequence === undefined) {
      return currentStateSequence - defaultSequence;
    }
    return (currentStateSequence + prevStateSequence) / 2;
  } else if (edge === "bottom") {
    const nextStateSequence = groupSates[currentStateIndex + 1]?.sequence || undefined;

    if (nextStateSequence === undefined) {
      return currentStateSequence + defaultSequence;
    }
    return (currentStateSequence + nextStateSequence) / 2;
  }
};
