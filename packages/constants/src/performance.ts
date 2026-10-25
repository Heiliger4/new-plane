import type { TKPIMetricType, TKPIRewardType, TPointTrigger } from "@plane/types";

export const TASK_COUNT: TKPIMetricType = "TASK_COUNT";
export const TASK_TIME_EFFICIENCY: TKPIMetricType = "TASK_TIME_EFFICIENCY";
export const LOW_BUG_COUNT: TKPIMetricType = "LOW_BUG_COUNT";

export const KPI_METRIC_TYPES: {
  key: TKPIMetricType;
  label: string;
  description: string;
  targetLabel: string;
}[] = [
  {
    key: TASK_COUNT,
    label: "Task count",
    description: "Completed work items in the month compared with the target.",
    targetLabel: "Target work items per month",
  },
  {
    key: TASK_TIME_EFFICIENCY,
    label: "Task time efficiency",
    description: "Target time ÷ effective time × 100, averaged over completed work items.",
    targetLabel: "Default target hours per work item",
  },
  {
    key: LOW_BUG_COUNT,
    label: "Low bug count",
    description: "Bugs logged against the developer's work. Zero bugs scores highest.",
    targetLabel: "Acceptable bugs per month",
  },
];

export const KPI_REWARD_TYPES: { key: TKPIRewardType; label: string; placeholder: string }[] = [
  { key: "SALARY_INCREASE", label: "Salary increase", placeholder: "5% Salary Increase" },
  { key: "POINTS", label: "Points", placeholder: "200" },
  { key: "EMPLOYEE_OF_THE_MONTH", label: "Employee of the Month", placeholder: "Spotlight on the dashboard" },
  { key: "CUSTOM", label: "Custom perk", placeholder: "Extra day off" },
];

export const POINT_TRIGGERS: {
  key: TPointTrigger;
  label: string;
  description: string;
  defaultPoints: number;
  thresholdLabel?: string;
  defaultThreshold?: number;
  isPenalty?: boolean;
}[] = [
  {
    key: "TASK_COMPLETED_EARLY",
    label: "Task completed early",
    description: "A work item is completed ahead of its target duration.",
    defaultPoints: 50,
    thresholdLabel: "% ahead of target",
    defaultThreshold: 20,
  },
  {
    key: "HIGH_PRIORITY_TASK_CLOSED",
    label: "Urgent or high priority closed",
    description: "An Urgent or High priority work item is completed.",
    defaultPoints: 30,
  },
  {
    key: "ZERO_BUGS_IN_RELEASE",
    label: "Zero-bug release",
    description: "A release ships with no bugs logged against its work items.",
    defaultPoints: 100,
  },
  {
    key: "ON_TIME_DELIVERY_STREAK",
    label: "On-time delivery streak",
    description: "Consecutive work items completed on or before their due date.",
    defaultPoints: 75,
    thresholdLabel: "Streak length",
    defaultThreshold: 5,
  },
  {
    key: "REGRESSION_BUG_LOGGED",
    label: "Regression bug logged",
    description: "A bug is logged against completed work. Deducts points.",
    defaultPoints: -20,
    isPenalty: true,
  },
];

export const LEADERBOARD_SIZES = [3, 5, 10];
