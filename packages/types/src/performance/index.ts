export type TKPIMetricType = "TASK_COUNT" | "TASK_TIME_EFFICIENCY" | "LOW_BUG_COUNT";

export type TKPIRewardType = "SALARY_INCREASE" | "POINTS" | "EMPLOYEE_OF_THE_MONTH" | "CUSTOM";

export type TPointTrigger =
  | "TASK_COMPLETED_EARLY"
  | "HIGH_PRIORITY_TASK_CLOSED"
  | "ZERO_BUGS_IN_RELEASE"
  | "CODE_REVIEW_APPROVED"
  | "ON_TIME_DELIVERY_STREAK"
  | "REGRESSION_BUG_LOGGED";

export type TUnderperformanceFlagStatus = "active" | "coaching_in_progress" | "resolved";

// time tracking
export type TStateTimerFlag = {
  state_id: string;
  is_timer_start: boolean;
  is_timer_stop: boolean;
};

export type TProjectStateTimers = {
  states: TStateTimerFlag[];
  can_edit?: boolean;
};

export interface IIssueTimeTracking {
  id: string;
  issue: string;
  project: string;
  workspace: string;
  auto_start_time: string | null;
  auto_stop_time: string | null;
  automatic_duration_seconds: number;
  current_automatic_duration_seconds: number;
  is_timer_running: boolean;
  target_duration_seconds: number | null;
  manual_duration_seconds: number | null;
  manual_set_by: string | null;
  manual_set_at: string | null;
  manual_reason: string | null;
  effective_duration_seconds: number;
  is_manually_overridden: boolean;
  updated_at: string;
}

export type TIssueTimeTrackingResponse = {
  issue_id: string;
  tracking: IIssueTimeTracking | null;
  can_override: boolean;
};

export type TTimeOverridePayload = {
  manual_duration_seconds?: number | null;
  manual_reason?: string | null;
  target_duration_seconds?: number | null;
};

// configuration
export interface IPerformanceSetting {
  id: string;
  workspace: string;
  is_spotlight_enabled: boolean;
  award_display_count: number;
  leaderboard_size: number;
  bug_label_names: string[];
  is_admin?: boolean;
  is_lead_or_admin?: boolean;
}

export interface IKPIReward {
  id: string;
  performance_level: string;
  reward_type: TKPIRewardType;
  reward_value: string;
}

export interface IKPIPerformanceLevel {
  id: string;
  kpi: string;
  name: string;
  description: string;
  min_score: string;
  max_score: string | null;
  color_hex: string;
  is_underperformance: boolean;
  rewards: IKPIReward[];
}

export interface IKPIDefinition {
  id: string;
  workspace: string;
  name: string;
  code: string;
  description: string;
  metric_type: TKPIMetricType;
  target_value: string;
  is_active: boolean;
  sort_order: number;
  levels: IKPIPerformanceLevel[];
}

export type TKPIDefinitionFormData = Pick<
  IKPIDefinition,
  "name" | "code" | "description" | "metric_type" | "target_value" | "is_active"
>;

export type TKPIPerformanceLevelFormData = Pick<
  IKPIPerformanceLevel,
  "name" | "description" | "min_score" | "max_score" | "color_hex" | "is_underperformance"
>;

export interface IDeveloperPointRule {
  id: string;
  workspace: string;
  name: string;
  trigger_event: TPointTrigger;
  points_delta: number;
  multiplier: string;
  threshold: number | null;
  is_active: boolean;
  awarded_points: number;
}

export type TDeveloperPointRuleFormData = Pick<
  IDeveloperPointRule,
  "name" | "trigger_event" | "points_delta" | "multiplier" | "threshold" | "is_active"
>;

export interface IDeveloperPointLedgerEntry {
  id: string;
  developer: string;
  rule: string | null;
  rule_name: string | null;
  trigger_event: TPointTrigger;
  points_awarded: number;
  reason: string;
  issue: string | null;
  created_at: string;
}

export interface IKPIEvaluation {
  id: string;
  developer: string;
  kpi: string | null;
  kpi_name: string | null;
  metric_type: TKPIMetricType;
  period_start: string;
  period_end: string;
  score: string;
  raw_value: string;
  task_count: number;
  effective_time_seconds: number;
  performance_level: string | null;
  performance_level_name: string;
  rewards: TEvaluationReward[];
  snapshot: Record<string, unknown>;
  trigger_issue: string | null;
  evaluated_at: string;
}

export type TEvaluationReward = {
  id?: string;
  reward_type: TKPIRewardType;
  reward_value: string;
};

export interface IUnderperformanceFlag {
  id: string;
  developer: string;
  team_lead: string | null;
  director: string | null;
  kpi: string | null;
  evaluation: string;
  evaluation_detail: IKPIEvaluation;
  status: TUnderperformanceFlagStatus;
  action_plan_notes: string;
  improvement_target: string;
  follow_up_date: string | null;
  resolved_at: string | null;
  created_at: string;
}

export interface IAwardImage {
  id: string;
  workspace: string;
  title: string;
  asset: string | null;
  image_url: string;
  display_url: string | null;
  display_order: number;
  is_active: boolean;
}

export type TAwardImageCreateResponse = {
  award_image: IAwardImage;
  upload_data: {
    url: string;
    fields: Record<string, string>;
  } | null;
};

// leaderboard & spotlight
export type TLeaderboardDeveloper = {
  id: string;
  display_name: string;
  first_name: string;
  last_name: string;
  avatar_url: string | null;
  role: string;
};

export type TLeaderboardLevel = {
  kpi_id: string;
  kpi_name: string | null;
  metric_type: TKPIMetricType;
  score: string;
  level_name: string;
  color_hex: string | null;
};

export type TLeaderboardRow = {
  rank: number;
  developer: TLeaderboardDeveloper;
  score: string;
  points: number;
  completed_count: number;
  time_efficiency: string | null;
  quality_score: string | null;
  bug_count: number | null;
  levels: TLeaderboardLevel[];
  rewards: TEvaluationReward[];
};

export type TEmployeeOfTheMonth = {
  is_enabled: boolean;
  award_display_count: number;
  leaderboard_size: number;
  award_images: IAwardImage[];
  employee_of_the_month: TLeaderboardRow | null;
  winner_period: string;
  is_provisional: boolean;
  month: string;
  leaderboard: TLeaderboardRow[];
  open_flag_count: number | null;
};
