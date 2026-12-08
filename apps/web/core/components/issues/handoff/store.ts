import { action, observable } from "mobx";
import type { TIssue } from "@plane/types";

export type THandoffKind = "handoff" | "send_back" | "resume";

/** The server's answer when a move starts a new stretch of work (code handoff_required). */
export type THandoffNeeds = {
  kind: THandoffKind;
  state_id: string;
  /** who may be assigned next; null: anyone */
  member_ids: string[] | null;
  needs_assignees: boolean;
  suggested_due_date: string | null;
  previous_due_date: string | null;
  /** any date goes to Approvals */
  needs_approval: boolean;
  error?: string;
};

export type THandoffRequest = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  /** the update that was refused (the move, and anything sent with it) */
  data: Partial<TIssue>;
  needs: THandoffNeeds;
};

/** The server's answer when the move needs new assignees and a due date, or undefined for any other error. */
export const handoffNeeds = (error: unknown): THandoffNeeds | undefined => {
  const body = error as (THandoffNeeds & { code?: string }) | undefined;
  return body?.code === "handoff_required" ? body : undefined;
};

/** The move waiting for its new stretch's details (one at a time). */
export const handoffRequest = observable.box<THandoffRequest | null>(null, { deep: false });

export const askForHandoff = action((request: THandoffRequest) => handoffRequest.set(request));
export const closeHandoff = action(() => handoffRequest.set(null));
