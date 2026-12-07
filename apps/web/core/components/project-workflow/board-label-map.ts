import { observable } from "mobx";

/** state id -> the open teamspace's label for it; board and list columns grouped by state read it */
export const teamStateLabels = observable.map<string, string>();

export const teamStateLabel = (stateId: string): string | undefined => teamStateLabels.get(stateId);
