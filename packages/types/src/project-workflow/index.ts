import type { TStateGroups } from "../state";

/** One step of a feature (PRD, UI design, Build...), done by one or more of the project's teamspaces */
export type TWorkflowStep = {
  id: string;
  name: string;
  sequence?: number;
  team_ids: string[];
  /** starts when every one of these steps is done; empty starts as soon as the feature gets its steps */
  after: string[];
  /** the steps this one may send work back to */
  send_back_to: string[];
  /** the project's states that make up this step (its group in filters); a state is in one step at most */
  state_ids?: string[];
  send_back_needs_bug: boolean;
};

/** A teamspace's own name for one of the project's states; the state underneath stays the same */
export type TWorkflowTeamLabel = {
  team_id: string;
  state_id: string;
  label: string;
};

export type TWorkflowTeam = {
  id: string;
  name: string;
  lead_id: string | null;
};

export type TWorkflowSettings = {
  enabled: boolean;
  steps: TWorkflowStep[];
  labels: TWorkflowTeamLabel[];
  teams: TWorkflowTeam[];
};

export type TWorkflowStepStatus = "done" | "now" | "next";

export type TWorkflowStepItem = {
  issue_id: string;
  name: string;
  sequence_id: number;
  state_id: string | null;
  state_name: string;
  state_group: TStateGroups;
  team_id: string | null;
  team_name: string;
  /** the team's label for the state, or the state's name */
  label: string;
  assignee_ids: string[];
  rework_count: number;
};

export type TFeatureWorkflowStep = {
  id: string;
  name: string;
  status: TWorkflowStepStatus;
  team_names: string[];
  after: string[];
  send_back_to: string[];
  send_back_needs_bug: boolean;
  items: TWorkflowStepItem[];
};

export type TFeatureWorkflow = {
  enabled: boolean;
  feature: { id: string; name: string; sequence_id: number; project_identifier: string };
  /** set when the work item asked about is one of the feature's step items */
  current_issue_id: string | null;
  can_add_steps: boolean;
  steps: TFeatureWorkflowStep[];
};

export type TWorkflowSendBack = {
  to: string[];
  reason: string;
  bug_id?: string;
  bug_name?: string;
};

/** One step item in a cell of the Workflow layout */
export type TWorkflowBoardItem = {
  issue_id: string;
  sequence_id: number;
  name: string;
  team_name: string;
  state_name: string;
  state_group: TStateGroups;
  label: string;
  assignee_ids: string[];
  rework_count: number;
  days_in_state: number;
  /** open and in the same state for stuck_days or more */
  stuck: boolean;
};

export type TWorkflowBoardCell = {
  step_id: string;
  /** "none": the feature has no item for this step (added after it got its steps) */
  status: TWorkflowStepStatus | "none";
  waits_for: string[];
  items: TWorkflowBoardItem[];
};

export type TWorkflowBoardFeature = {
  id: string;
  sequence_id: number;
  name: string;
  state_name: string;
  state_group: TStateGroups;
  target_date: string | null;
  current_steps: string[];
  done: number;
  total: number;
  cells: TWorkflowBoardCell[];
};

export type TWorkflowBoard = {
  enabled: boolean;
  project_identifier: string;
  stuck_days: number;
  steps: { id: string; name: string; team_names: string[] }[];
  features: TWorkflowBoardFeature[];
};
