import type { TLogoProps } from "../common";
import type { TIssuePriorities } from "../issues";
import type { TStateGroups } from "../state";
import type { IIssueDisplayFilterOptions, IIssueDisplayProperties, TWorkItemFilterExpression } from "../view-props";

/** One box of the work item permissions grid: "own" is created by or assigned to the person (delete: created by) */
export type TWorkItemPermissionKey =
  | "create"
  | "view_own"
  | "view_others"
  | "edit_own"
  | "edit_others"
  | "move_own"
  | "move_others"
  | "delete_own"
  | "delete_others"
  /** importing from Excel: new work items (into the Backlog), and updates to their own / others' work items */
  | "import_create"
  | "import_edit_own"
  | "import_edit_others";

/** Work item properties with their own boxes; a property follows its group (edit, or move for state and assignees) */
export type TWorkItemProperty =
  | "title_description"
  | "state"
  | "assignees"
  | "priority"
  | "start_date"
  | "target_date"
  | "estimate"
  | "parent"
  | "labels";

/** What a teamspace's people may do with work items, their own and others' (workspace admins can do everything) */
export type TWorkItemPermissions = Record<TWorkItemPermissionKey, boolean> & {
  /** per property: may they change it on their own work items, and on others' */
  fields: Record<TWorkItemProperty, { own: boolean; others: boolean }>;
};

/** A workspace-wide team (Frontend, Backend, DBA...) that projects enable as project teamspaces */
export interface IGlobalTeam {
  id: string;
  name: string;
  description: string;
  logo_props: TLogoProps | Record<string, never>;
  /** new workspace members start in the default team */
  is_default: boolean;
  /** the KPI template its people are scored with; its project teamspaces follow it */
  kpi_template_key: string;
  /** whether its people may create, edit and delete work items (workspace admins always can) */
  can_create_work_items: boolean;
  /** whether its people may move work items (change their state or order); off with create too means view only */
  can_move_work_items: boolean;
  /** the permissions grid (a teamspace saved before the grid has its level read as one); the two flags follow it */
  work_item_permissions: TWorkItemPermissions;
  /** whether its people accept or decline intake work items in the projects the teamspace works on */
  can_decide_intake: boolean;
  /** whether its people hand work over to another teamspace's state */
  can_move_across_teams: boolean;
  /** whether its people send work back to a teamspace it was with before */
  can_send_back: boolean;
  /** whether the teamspace appears on the dashboard */
  appear_on_dashboard: boolean;
  /** whether everyone in it gets the evening report of the work items its people missed that day */
  daily_report: boolean;
  /** rate the leads of its project teamspaces in every project; set in Settings, Directors */
  director_ids: string[];
  sort_order: number;
  member_ids: string[];
  /** projects that have this team enabled */
  project_ids: string[];
}

export interface IGlobalTeamsResponse {
  teams: IGlobalTeam[];
  /** non-guest workspace members in no global team yet */
  unassigned_member_ids: string[];
}

export type TGlobalTeamFormData = Partial<
  Pick<
    IGlobalTeam,
    | "name"
    | "description"
    | "is_default"
    | "member_ids"
    | "kpi_template_key"
    | "can_create_work_items"
    | "can_move_work_items"
    | "work_item_permissions"
    | "can_decide_intake"
    | "can_move_across_teams"
    | "can_send_back"
    | "appear_on_dashboard"
    | "daily_report"
  > & {
    logo_props: TLogoProps;
  }
>;

export interface IProjectTeam {
  id: string;
  /** the global teamspace this project teamspace was enabled from; it carries its name */
  global_team_id: string | null;
  /** its global teamspace appears on the dashboard */
  appear_on_dashboard: boolean;
  name: string;
  description: string;
  description_html: string;
  logo_props: TLogoProps | Record<string, never>;
  sort_order: number;
  /** the first of `lead_ids` */
  lead_id: string | null;
  /** a teamspace can have several leads */
  lead_ids: string[];
  /** rate the leads on the KPI rating dimensions */
  director_ids: string[];
  /** key of the KPI template this teamspace is scored with */
  kpi_template_key: string;
  member_ids: string[];
  project_id: string;
  workspace_id: string;
  work_item_count: number;
  completed_work_item_count: number;
  created_by: string | null;
  created_at: string;
  updated_at: string;
}

export type TProjectTeamFormData = {
  /** required when enabling a teamspace in a project */
  global_team_id?: string;
  name?: string;
  description?: string;
  description_html?: string;
  logo_props?: TLogoProps;
  lead_ids?: string[];
  kpi_template_key?: string;
  member_ids?: string[];
};

export type TProjectTeamCycleStatus = "CURRENT" | "UPCOMING" | "COMPLETED" | "DRAFT";

export interface IProjectTeamCycle {
  id: string;
  name: string;
  description: string;
  start_date: string | null;
  end_date: string | null;
  owned_by_id: string;
  logo_props: TLogoProps | Record<string, never>;
  project_id: string;
  workspace_id: string;
  status: TProjectTeamCycleStatus;
  /** work items in the cycle assigned to teamspace members */
  total_issues: number;
  /** every work item in the cycle, for context only */
  project_total_issues: number;
  backlog_issues: number;
  unstarted_issues: number;
  started_issues: number;
  on_hold_issues: number;
  completed_issues: number;
  cancelled_issues: number;
  total_estimate_points: number;
  completed_estimate_points: number;
  /** percentage of non-cancelled team work items that are completed */
  progress: number;
  /** pending team work items per day (null for days after today) next to the ideal line */
  burndown: { date: string; pending: number | null; ideal: number }[];
  ideal_pending_today: number | null;
  /** positive when the team is behind the ideal line, negative when ahead */
  trailing_by: number | null;
}

export type TProjectTeamCycleWorkItem = {
  id: string;
  name: string;
  sequence_id: number;
  priority: TIssuePriorities | null;
  state_id: string | null;
  state_group: TStateGroups | null;
  start_date: string | null;
  target_date: string | null;
  estimate_point: string | null;
  assignee_ids: string[];
};

export type TProjectTeamCycleDistribution = {
  state_groups: Record<TStateGroups, number>;
  states: { id: string; name: string; color: string; group: TStateGroups; count: number }[];
  assignees: { assignee_id: string; total: number; completed: number }[];
  labels: { label_id: string; name: string; color: string; total: number; completed: number }[];
  work_items: TProjectTeamCycleWorkItem[];
};

export interface IProjectTeamCycleDetail extends IProjectTeamCycle {
  distribution: TProjectTeamCycleDistribution;
}

export type TProjectTeamProgressSplit = { total: number; completed: number; pending: number };

export type TProjectTeamChartBar = { key: string; pending: number; completed: number };

export type TProjectTeamProgress = {
  total_work_items: number;
  completed_work_items: number;
  cancelled_work_items: number;
  pending_work_items: number;
  overdue_work_items: number;
  overdue: {
    id: string;
    name: string;
    sequence_id: number;
    target_date: string;
    priority: TIssuePriorities | null;
    state_id: string | null;
  }[];
  chart: {
    due_date: TProjectTeamChartBar[];
    start_date: TProjectTeamChartBar[];
    priority: TProjectTeamChartBar[];
  };
  no_due_date_work_items: number;
  no_start_date_work_items: number;
  linked: { cycles: number; views: number; pages: number };
  by_due_date: Partial<Record<"overdue" | "today" | "this_week" | "later" | "no_date", TProjectTeamProgressSplit>>;
  by_start_date: Partial<Record<"started" | "upcoming" | "no_date", TProjectTeamProgressSplit>>;
  by_priority: Partial<Record<TIssuePriorities, TProjectTeamProgressSplit>>;
  by_state_group: Record<TStateGroups, number>;
  by_state: {
    state_id: string;
    name: string | null;
    color: string | null;
    group: TStateGroups | null;
    count: number;
  }[];
  by_member: { member_id: string; total: number; completed: number }[];
};

export type TProjectTeamRelationNode = {
  id: string;
  name: string;
  sequence_id: number;
  state_group: TStateGroups | null;
  state_id: string | null;
  priority: TIssuePriorities | null;
  assignee_ids: string[];
  is_team_work_item: boolean;
};

export type TProjectTeamRelations = {
  nodes: TProjectTeamRelationNode[];
  edges: { id: string; blocking_id: string; blocked_id: string }[];
};

export interface IProjectTeamComment {
  id: string;
  team: string;
  actor: string;
  comment_html: string;
  comment_stripped: string;
  edited_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface IProjectTeamActivity {
  id: string;
  team: string;
  actor: string | null;
  verb: string;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
  old_identifier: string | null;
  new_identifier: string | null;
  created_at: string;
}

export interface IProjectTeamView {
  id: string;
  team: string;
  name: string;
  description: string;
  rich_filters: TWorkItemFilterExpression;
  display_filters: IIssueDisplayFilterOptions;
  display_properties: IIssueDisplayProperties;
  logo_props: TLogoProps | Record<string, never>;
  owned_by: string;
  created_at: string;
  updated_at: string;
}

export type TProjectTeamPageAccessLevel = "private" | "teamspace" | "project" | "specific_users" | "public";

export interface IProjectTeamPage {
  id: string;
  team: string;
  project: string;
  workspace: string;
  name: string;
  description_html: string;
  access_level: TProjectTeamPageAccessLevel;
  logo_props: TLogoProps | Record<string, never>;
  is_published: boolean;
  shared_user_ids: string[];
  /** whether the people it's shared with may edit it (otherwise view only) */
  shared_can_edit: boolean;
  created_by: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
  // only returned by the detail and share endpoints
  can_edit?: boolean;
  can_share?: boolean;
  secret_token?: string | null;
  // only returned by the project shared pages endpoint
  team_name?: string;
}

export type TProjectTeamPageShareData = {
  access_level: TProjectTeamPageAccessLevel;
  shared_user_ids?: string[];
  can_edit?: boolean;
};

export type TPublicProjectTeamPage = {
  name: string;
  description_html: string;
  logo_props: TLogoProps | Record<string, never>;
  team_name: string;
  project_name: string;
  workspace_name: string;
  updated_at: string;
};

export type TProjectTeamUserProperties = {
  id: string;
  team: string;
  user: string;
  filters: Record<string, unknown>;
  display_filters: IIssueDisplayFilterOptions;
  display_properties: IIssueDisplayProperties;
  rich_filters: TWorkItemFilterExpression;
};
