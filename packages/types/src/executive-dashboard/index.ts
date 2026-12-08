/** Work item counts. `completion` is null when there is nothing to measure (not 0%). */
export interface IDashboardStats {
  total: number;
  completed: number;
  in_progress: number;
  not_started: number;
  remaining: number;
  cancelled: number;
  overdue: number;
  blocked: number;
  completion: number | null;
}

/** Derived from the project's work (projects have no status field); risks are separate counts */
export type TDashboardProjectStatus = "not_started" | "in_progress" | "completed";

/** Dated sprints delivered so far */
export interface IDashboardSprintsDelivered {
  completed: number;
  total: number;
}
export type TDashboardSprintStatus = "current" | "upcoming" | "completed" | "draft";

export interface IDashboardSprint {
  id: string;
  name: string;
  status: TDashboardSprintStatus;
  start_date: string | null;
  end_date: string | null;
  stats: IDashboardStats;
}

export interface IDashboardModule {
  id: string;
  name: string;
  status: string;
  start_date: string | null;
  target_date: string | null;
  lead_id: string | null;
  stats: IDashboardStats;
}

export interface IDashboardProjectCard {
  id: string;
  name: string;
  identifier: string;
  logo_props: Record<string, unknown>;
  project_lead_id: string | null;
  project_lead_ids: string[];
  cycles_enabled: boolean;
  modules_enabled: boolean;
  status: TDashboardProjectStatus;
  stats: IDashboardStats;
  current_sprint: IDashboardSprint | null;
  next_sprint: IDashboardSprint | null;
  sprint_count: number;
  sprints_delivered: IDashboardSprintsDelivered;
  /** sprint-by-sprint delivery; null when no sprint has finished */
  delivery: { velocity: number | null; average_sprint_completion: number | null; finished_sprints: number };
  /** the last finished sprints, oldest first */
  recent_sprints: IDashboardSprint[];
  /** active non-guest project members */
  people_count: number;
  teamspace_count: number;
  modules: IDashboardModule[];
}

export interface IDashboardProjectDetail {
  id: string;
  name: string;
  identifier: string;
  logo_props: Record<string, unknown>;
  status: TDashboardProjectStatus;
  stats: IDashboardStats;
  /** work items with no assignee, counted like `stats.total` (cancelled left out) */
  unassigned: number;
  /** those items (up to 25), oldest first */
  unassigned_items: IDashboardWorkItem[];
  cycles_enabled: boolean;
  modules_enabled: boolean;
  sprints: IDashboardSprint[];
  sprints_delivered: IDashboardSprintsDelivered;
  modules: IDashboardModule[];
  /** the project leads, then the leads of each teamspace on the dashboard */
  leads: IDashboardLead[];
  /** the top of the team structure; empty when nobody holds the role */
  cto_ids: string[];
  project_manager_ids: string[];
}

/** A lead role in a project and the person in it, if any */
export interface IDashboardLead {
  /** "project" for the project lead, else the project teamspace's id */
  key: string;
  title: string;
  /** everyone in the role (empty when nobody is) */
  member_ids: string[];
}

export interface IDashboardWorkItem {
  id: string;
  name: string;
  identifier: string;
  project_id: string;
  state_name: string | null;
  state_group: string | null;
  target_date: string | null;
}

/** The project's work items behind one of its stat cards (the first page of them), with their assignees */
export type TDashboardItemKind = "completed" | "in_progress" | "not_started" | "overdue" | "blocked" | "unassigned";
export interface IDashboardProjectItems {
  kind: TDashboardItemKind;
  /** every matching item; `items` holds the first of them */
  total: number;
  items: (IDashboardWorkItem & { assignee_ids: string[] })[];
}

/** A single sprint or module, with its per-assignee split and problem items */
export interface IDashboardBreakdown {
  id: string;
  name: string;
  status: string;
  stats: IDashboardStats;
  assignees: { member_id: string; stats: IDashboardStats }[];
  unassigned: IDashboardStats;
  overdue_items: IDashboardWorkItem[];
  blocked_items: IDashboardWorkItem[];
  /** modules only: progress per teamspace of the project, the teams with the most overdue work first */
  teamspaces?: IDashboardModuleTeamspace[];
}

/**
 * A module's work items that belong to one teamspace (through their assignees, or the creator when nobody is
 * assigned); `id` null is the "No teamspace" row.
 */
export interface IDashboardModuleTeamspace {
  id: string | null;
  name: string;
  lead_ids: string[];
  stats: IDashboardStats;
  overdue_items: (IDashboardWorkItem & {
    assignee_ids: string[];
    created_by_id: string | null;
    /** every teamspace it counts for; empty under "No teamspace" */
    teamspace_names: string[];
  })[];
}

export interface IDashboardTeamspace {
  id: string;
  name: string;
  logo_props: Record<string, unknown>;
  project_id: string;
  project_name: string;
  lead_id: string | null;
  lead_ids: string[];
  member_ids: string[];
  /** leads first; each person's work in the teamspace's project */
  members: { member_id: string; is_lead: boolean; role: string; stats: IDashboardStats }[];
  stats: IDashboardStats;
}

export interface IDashboardTeamspaceDetail extends IDashboardTeamspace {
  sprints: IDashboardSprint[];
  default_sprint_id: string | null;
}

export interface IDashboardWorkloadRow {
  member_id: string;
  is_lead: boolean;
  /** job title, or the workspace role name */
  role: string;
  assigned: number;
  completed: number;
  in_progress: number;
  overdue: number;
  completion: number | null;
  /** the person's work across every project the viewer can see */
  all_projects: { open: number; total: number; completed: number; project_count: number };
}

export interface IDashboardWorkload {
  team: { id: string; name: string; lead_id: string | null; lead_ids: string[] };
  sprint: IDashboardSprint;
  members: IDashboardWorkloadRow[];
  team_stats: IDashboardStats;
}

/** One person's work across all the projects the viewer can see */
export interface IDashboardPerson {
  member_id: string;
  display_name: string;
  avatar_url: string | null;
  role: string;
  /** their workspace role (Admin, Director, C-Suite, Super Admin...) */
  workspace_role?: string;
  stats: IDashboardStats;
  projects: { project_id: string; project_name: string; stats: IDashboardStats }[];
  teamspaces: { id: string; name: string; is_lead: boolean; project_id: string }[];
  /** the workspace-wide teamspace they belong to (Frontend, Backend...), if any */
  global_team: { id: string; name: string } | null;
  /** times work came back to them for rework */
  sent_back?: number;
}

/** A work item on the Overdue and On hold pages, with what it needs to be followed up */
export interface IDashboardDetailedItem extends IDashboardWorkItem {
  state_color: string | null;
  assignee_ids: string[];
  /** the team leads of the assignees' teamspaces in its project */
  team_lead_ids?: string[];
  modules: { id: string; name: string }[];
}

interface IDashboardProjectGroup {
  id: string;
  name: string;
  identifier: string;
  logo_props: Record<string, unknown>;
  total: number;
}

/** Every overdue work item in the viewer's projects, grouped by project, most overdue first */
export interface IDashboardOverdue {
  total: number;
  /** under a week late (1 to 6 days), 1 to 4 weeks (7 to 30 days), over a month (31 days or more) */
  buckets: { under_week: number; weeks: number; over_month: number };
  projects: (IDashboardProjectGroup & {
    items: (IDashboardDetailedItem & {
      days_overdue: number;
      /** times it was sent back for rework */
      sent_back?: number;
      /** the teamspaces of the state it is late in (e.g. QA) */
      state_teams?: string[];
    })[];
  })[];
}

/** The keys of the three built-in On Hold states, in the order the dashboard shows them */
export type TDashboardOnHoldKey = "internal_on_hold" | "third_party_on_hold" | "parked";

/** The work items in the three built-in On Hold states, grouped by project and state */
export interface IDashboardOnHold {
  total: number;
  counts: Record<TDashboardOnHoldKey, number>;
  projects: (IDashboardProjectGroup & {
    sections: {
      key: TDashboardOnHoldKey;
      state_id: string;
      name: string;
      color: string;
      items: IDashboardDetailedItem[];
    }[];
  })[];
}

/** A work item on a person's row of the People page */
export interface IDashboardPersonItem extends IDashboardDetailedItem {
  project_name: string;
  is_done: boolean;
  is_overdue: boolean;
}
