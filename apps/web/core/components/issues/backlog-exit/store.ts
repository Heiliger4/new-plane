import { action, observable } from "mobx";
import type { TIssue } from "@plane/types";

/** What a work item still needs before it may leave Backlog (the server's list, in the order to ask for it). */
export type TBacklogExitField = "start_date" | "target_date" | "assignees";

export type TBacklogExitRequest = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  /** the update that was refused (the move, and anything sent with it) */
  data: Partial<TIssue>;
  missing: TBacklogExitField[];
};

const FIELDS = new Set<string>(["start_date", "target_date", "assignees"]);

/** The server's answer when a work item can't leave Backlog yet, or undefined for any other error. */
export const backlogExitMissing = (error: unknown): TBacklogExitField[] | undefined => {
  const body = error as { code?: string; missing?: string[] } | undefined;
  if (body?.code !== "backlog_exit_incomplete") return undefined;
  const missing = (body.missing ?? []).filter((field): field is TBacklogExitField => FIELDS.has(field));
  return missing.length > 0 ? missing : undefined;
};

/** The move out of Backlog waiting for its missing details (one at a time; the window asks for them). */
export const backlogExitRequest = observable.box<TBacklogExitRequest | null>(null, { deep: false });

export const askForBacklogExit = action((request: TBacklogExitRequest) => backlogExitRequest.set(request));
export const closeBacklogExit = action(() => backlogExitRequest.set(null));
