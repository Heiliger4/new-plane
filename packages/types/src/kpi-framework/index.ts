export type TKPIDataSource =
  | "work_items"
  | "rating"
  | "issue_tracker"
  | "incident_management"
  | "security_scanner"
  // Templates registered later may bring their own sources
  | (string & {});

export type TKPISourceStatus = "live" | "cached" | "mock" | "fallback";

export type TKPIVersionStatus = "draft" | "active" | "historical";

/** A registered calculation formula; every dimension of a version uses one */
export interface IKPIFormula {
  key: string;
  label: string;
  short_label: string;
  description: string;
  /** human-readable formula, e.g. "max(0, 100 − Σ bugs × severity deduction)" */
  formula: string;
  source: TKPIDataSource;
  is_rating: boolean;
  rating_cadence_days: number | null;
  default_rating: number | null;
}

export interface IKPIVersionDimension {
  key: string;
  /** key of the IKPIFormula that scores this dimension */
  formula: string;
  label: string;
  short_label: string;
  description: string;
  /** built into the template: can be disabled but not removed */
  is_core: boolean;
  weight: number;
  enabled: boolean;
  last_enabled_weight: number;
}

export interface IKPIScheduleRules {
  day_cost_rate: number;
  bonus_active: boolean;
  penalty_active: boolean;
}

export interface IKPITemplateVersion {
  id: string;
  template_key: string;
  version: string;
  status: TKPIVersionStatus;
  enforced_date: string | null;
  notes: string;
  dimensions: IKPIVersionDimension[];
  schedule_rules: IKPIScheduleRules;
  total_weight: number;
  created_at: string;
  updated_at: string;
}

export interface IKPITemplate {
  key: string;
  name: string;
  description: string;
  /** the protected default template */
  is_system: boolean;
  /** created by this workspace (deletable when no teamspace uses it) */
  is_custom: boolean;
  /** false for catalog placeholders that have no dimensions yet (no versions, not selectable) */
  is_configured: boolean;
  base_template_key: string | null;
  default_schedule_rules: IKPIScheduleRules;
  active_version_id: string | null;
  teamspace_count: number;
  /** newest first */
  versions: IKPITemplateVersion[];
}

export interface IKPIRatingStep {
  label: string;
  score: number;
}

export interface IKPIDataSourceInfo {
  source: TKPIDataSource;
  label: string;
  endpoint: string;
  is_configured: boolean;
}

export interface IKPICatalog {
  templates: IKPITemplate[];
  formulas: IKPIFormula[];
  bug_severities: { severity: string; deduction: number; description: string }[];
  rating_scale: IKPIRatingStep[];
  data_sources: IKPIDataSourceInfo[];
  is_admin: boolean;
}

export type TKPINewDimension = {
  label: string;
  key?: string;
  short_label?: string;
  formula: string;
  weight: number;
  description?: string;
};

export type TKPIVersionUpdate = {
  dimensions?: Partial<IKPIVersionDimension>[];
  add_dimension?: TKPINewDimension;
  remove_dimension?: string;
  schedule_rules?: Partial<IKPIScheduleRules>;
  notes?: string;
  auto_balance?: boolean;
};

export interface IKPICalculationRun {
  id: string;
  trigger: "manual" | "scheduled";
  status: "running" | "succeeded" | "failed";
  period_start: string;
  period_end: string;
  started_at: string;
  finished_at: string | null;
  record_count: number;
  error: string;
  source_status: Record<string, TKPISourceStatus>;
}

export interface IKPICalculationStatus {
  lock: { trigger_type: string; start_time?: string; run_id?: string | null } | null;
  last_run: IKPICalculationRun | null;
  last_successful_run: IKPICalculationRun | null;
  can_recalculate: boolean;
}

export interface IKPIScoredDimension {
  key: string;
  /** absent on scores calculated before custom dimensions existed */
  formula?: string;
  label: string;
  source: TKPIDataSource;
  weight: number;
  enabled: boolean;
  score: string;
  weighted_score: string;
  has_data: boolean;
  inputs: Record<string, unknown>;
}

export interface IKPIScoredWorkItem {
  id: string;
  name: string;
  identifier: string;
  /** the work item's level on the workspace estimate scale (1-6); unestimated items count as level 1 */
  estimate_level?: number;
  estimate_name?: string;
  estimate_assigned?: boolean;
  /** scorecards calculated before estimates replaced task weights */
  weight_key?: string | null;
  weight_label?: string | null;
  weight_assigned?: boolean;
  start_date: string | null;
  target_date: string | null;
  completed_date: string | null;
  variance_days: number;
  base_points: number;
  bonus_points: number;
  penalty_points: number;
  net_points: number;
  version: string | null;
}

export interface IKPILifecycle {
  difficulty_points: number;
  time_points: number;
  completed_count: number;
  on_time_count: number;
  total_points: number;
  bug_deduction: number;
  unestimated_count?: number;
  /** scorecards calculated before estimates replaced task weights */
  unweighted_count?: number;
  qa_bugs: number;
  prod_bugs: number;
  work_items: IKPIScoredWorkItem[];
}

export interface IKPIScoreSnapshot {
  id: string;
  member_id: string;
  team_id: string | null;
  team_name: string | null;
  /** the workspace teamspace (global team) the score is grouped under */
  global_team_id: string | null;
  global_team_name: string | null;
  project_id: string | null;
  template_key: string;
  version: string;
  overall_score: string;
  is_best: boolean;
  is_lead: boolean;
  dimensions: IKPIScoredDimension[];
  lifecycle: IKPILifecycle;
  warnings: string[];
}

export interface IKPILeaderboardRow extends IKPIScoreSnapshot {
  rank: number;
  team_names: string[];
}

export interface IKPILeaderboard {
  run: IKPICalculationRun | null;
  rows: IKPILeaderboardRow[];
  /** teamspaces scored in the run */
  teams: { id: string; name: string; template_key: string; global_team_id: string | null }[];
  can_view_all: boolean;
  /** each workspace teamspace's score: the sum of its members' best scores divided by how many there are */
  teamspace_scores?: { global_team_id: string; name: string; score: string; members: number; rank: number }[];
  /** the "Leaderboard size" setting: rows shown before "Show all" */
  size?: number;
}

export interface IKPIScorecard {
  run: IKPICalculationRun | null;
  snapshots: IKPIScoreSnapshot[];
}

export interface IKPIMemberRating {
  score: number;
  rated_at: string;
  rated_by: string | null;
  next_due: string;
  /** a director rating of the lead stands for its cycle: no director can change it until next_due */
  locked?: boolean;
}

export interface IKPIRatingPanel {
  team_id: string;
  template: { key: string; name: string };
  evaluator_role: "lead" | "director" | null;
  lead_id: string | null;
  lead_ids: string[];
  /** a teamspace can have several directors */
  director_ids: string[];
  rating_dimensions: {
    key: string;
    formula: string;
    label: string;
    description: string;
    cadence_days: number | null;
    default_rating: number | null;
  }[];
  rating_scale: IKPIRatingStep[];
  members: {
    member_id: string;
    is_lead: boolean;
    can_rate: boolean;
    ratings: Record<string, IKPIMemberRating | null>;
  }[];
}

export type TKPIRatingSubmission = { member_id: string; dimension_key: string; score: number };

export type TKPICustomTemplateFormData = {
  name: string;
  key?: string;
  description?: string;
  base_template_key: string;
};

export interface IKPIDirectorRow {
  id: string;
  name: string;
  project_id: string;
  project_name: string;
  project_identifier: string;
  lead_id: string | null;
  lead_ids: string[];
  director_ids: string[];
  kpi_template_key: string;
  member_count: number;
  logo_props: Record<string, unknown>;
}

/** A global teamspace's directors, shared by every project that uses the teamspace */
export interface IKPIGlobalDirectorRow {
  id: string;
  name: string;
  director_ids: string[];
  kpi_template_key: string;
  member_count: number;
  logo_props: Record<string, unknown>;
  /** the projects that use it, each with its own lead */
  projects: {
    team_id: string;
    project_id: string;
    project_name: string;
    project_identifier: string;
    lead_id: string | null;
    lead_ids: string[];
  }[];
}

export interface IKPIDirectorsResponse {
  can_assign: boolean;
  /** members whose role lets them direct a teamspace (never the C-Suite) */
  eligible_director_ids: string[];
  /** C-Suite members, to flag assignments made before the C-Suite was ruled out */
  ceo_ids?: string[];
  /** every global teamspace for assigners; otherwise the ones the user directs */
  teams: IKPIGlobalDirectorRow[];
  /** the project teamspaces whose leads the user rates */
  directed_teams: IKPIDirectorRow[];
}

/** A person's standing in a global teamspace for a month */
export interface IKPIAwardRow {
  member_id: string;
  project_id: string | null;
  project_name: string | null;
  /** hidden unless the viewer may see everyone's scores */
  score: string | null;
  completed_count: number;
  on_time_count: number;
  difficulty_points: number;
}

/** One global teamspace's Employee of the Month */
export interface IKPIEmployeeOfTheMonth {
  global_team: { id: string; name: string };
  /** how many people were ranked in this team */
  ranked: number;
  winner: IKPIAwardRow | null;
  /** this month's top five so far */
  leaders: IKPIAwardRow[];
}

export interface IKPIEmployeeOfTheMonthResponse {
  period_start: string;
  /** the month isn't over, so the winners can still change */
  is_provisional: boolean;
  /** the current month (the leaders' month) */
  month: string;
  results: IKPIEmployeeOfTheMonth[];
}
