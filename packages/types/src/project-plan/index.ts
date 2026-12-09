/** A project plan: phases of deliverables, each with a live scope, and a weekly status update. */

export type TPlanHealth = "on_track" | "at_risk" | "off_track";
export type TPlanDeliverableStatus = "completed" | "pending" | "not_started" | "in_progress";
export type TPlanScopeKind = "module" | "issue" | "release";

export type TPlanPhase = { id: string; name: string; sort_order: number };

export type TPlanSummary = {
  deliverables: number;
  progress: number;
  completed: number;
  in_progress: number;
  not_started: number;
  pending: number;
  overdue: number;
  longest_overdue_days: number;
  new_requirements: number;
  suggested_health: TPlanHealth;
};

export type TPlanDeliverable = {
  id: string;
  phase_id: string;
  name: string;
  sort_order: number;
  owner_id: string | null;
  start_date: string | null;
  due_date: string | null;
  baseline_due_date: string | null;
  slip_days: number;
  added_after_baseline: boolean;
  items_total: number;
  items_done: number;
  is_manual: boolean;
  progress: number;
  status: TPlanDeliverableStatus;
  overdue_days: number;
  pending_reason: string;
  latest_remark: string | null;
  latest_remark_at: string | null;
  /** short labels of its scope, in the plan's table */
  scope?: { kind: "module" | "release" | "issues"; name: string }[];
};

export type TProjectPlan = {
  id: string;
  project_id: string;
  /** the project's Project Managers */
  manager_ids: string[];
  baseline_at: string | null;
  phases: TPlanPhase[];
  deliverables: TPlanDeliverable[];
  summary: TPlanSummary;
  can_edit: boolean;
};

export type TPlanScopeEntry = { id: string; kind: TPlanScopeKind; target_id: string; name: string };

export type TPlanScopeItem = {
  id: string;
  name: string;
  identifier: string;
  project_identifier: string;
  project_id: string;
  sequence_id: number;
  state_id: string | null;
  state_group: string | null;
  state_name: string;
  scope_ids: string[];
  shared: boolean;
  sub_done: number;
  sub_total: number;
};

export type TPlanAction = {
  id: string;
  title: string;
  assignee_id: string | null;
  due_date: string | null;
  done_at: string | null;
};

export type TPlanRemark = { id: string; text: string; created_by: string | null; created_at: string };

export type TPlanDeliverableDetail = Omit<TPlanDeliverable, "scope"> & {
  plan_id: string;
  description: string;
  manual_progress: number | null;
  baseline_start_date: string | null;
  scope: TPlanScopeEntry[];
  items: TPlanScopeItem[];
  actions: TPlanAction[];
  remarks: TPlanRemark[];
  can_edit: boolean;
  can_keep: boolean;
};

export type TPlanDeliverableFormData = {
  name: string;
  phase_id: string;
  owner_id: string | null;
  start_date: string | null;
  due_date: string | null;
  description: string;
  manual_progress: number | null;
  pending_reason: string;
};

export type TPlanUpdateRow = {
  deliverable_id: string;
  phase_id: string;
  phase_name: string;
  phase_order: number;
  deliverable: string;
  owner_id: string | null;
  owner_name: string | null;
  due_date: string | null;
  baseline_due_date: string | null;
  slip_days: number;
  added_after_baseline: boolean;
  items_total: number;
  items_done: number;
  is_manual: boolean;
  progress: number;
  status: TPlanDeliverableStatus;
  overdue_days: number;
  pending_reason: string;
  latest_remark: string | null;
};

export type TPlanStatusUpdate = {
  id: string;
  week_start: string;
  status: "draft" | "published";
  health: TPlanHealth | "";
  suggested_health: TPlanHealth;
  risks: string;
  data: {
    rows: TPlanUpdateRow[];
    summary: TPlanSummary;
    previous: { id: string; week_start: string; progress: number; completed: number; overdue: number } | null;
    changes: { completed: string[]; slipped: string[]; added: string[]; pending: string[] };
  };
  published_at: string | null;
  published_by: string | null;
  auto_published: boolean;
  can_edit: boolean;
  /** published only: where each deliverable stands now, by deliverable id */
  live: Record<string, { status: TPlanDeliverableStatus; progress: number }>;
};

export type TPlanStatusUpdateListItem = {
  id: string;
  week_start: string;
  status: "draft" | "published";
  health: TPlanHealth | "";
  progress: number;
  published_at: string | null;
};

export type TPlanPortfolioProject = {
  project_id: string;
  name: string;
  identifier: string;
  manager_ids: string[];
  health: TPlanHealth;
  health_set: boolean;
  progress: number;
  deliverables: number;
  overdue: number;
  last_update: string | null;
  last_update_id: string | null;
  stale: boolean;
  risks: string;
};
