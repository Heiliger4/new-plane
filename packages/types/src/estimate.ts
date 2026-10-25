import type { EEstimateSystem, EEstimateUpdateStages } from "./enums";

export interface IEstimatePoint {
  id: string | undefined;
  key: number | undefined;
  value: string | undefined;
  description: string | undefined;
  workspace: string | undefined;
  project: string | undefined;
  estimate: string | undefined;
  created_at: Date | undefined;
  updated_at: Date | undefined;
  created_by: string | undefined;
  updated_by: string | undefined;
  /** what the level is worth today on the workspace estimate scale */
  kpi_points?: number;
  kpi_percentage?: number;
}

export type TEstimateSystemKeys = EEstimateSystem.POINTS | EEstimateSystem.CATEGORIES | EEstimateSystem.TIME;

export interface IEstimate {
  id: string | undefined;
  name: string | undefined;
  description: string | undefined;
  type: TEstimateSystemKeys | undefined; // categories, points, time
  points: IEstimatePoint[] | undefined;
  workspace: string | undefined;
  project: string | undefined;
  last_used: boolean | undefined;
  created_at: Date | undefined;
  updated_at: Date | undefined;
  created_by: string | undefined;
  updated_by: string | undefined;
}

export interface IEstimateFormData {
  estimate?: {
    name?: string;
    type?: string;
    last_used?: boolean;
  };
  estimate_points: {
    id?: string | undefined;
    key: number;
    value: string;
  }[];
}

export type TEstimatePointsObject = {
  id?: string | undefined;
  key: number;
  value: string;
};

export type TTemplateValues = {
  title: string;
  i18n_title: string;
  values: TEstimatePointsObject[];
  hide?: boolean;
};

export type TEstimateSystem = {
  name: string;
  i18n_name: string;
  templates: Record<string, TTemplateValues>;
  is_available: boolean;
  is_ee: boolean;
};

export type TEstimateSystems = {
  [K in TEstimateSystemKeys]: TEstimateSystem;
};

// update estimates
export type TEstimateUpdateStageKeys =
  | EEstimateUpdateStages.CREATE
  | EEstimateUpdateStages.EDIT
  | EEstimateUpdateStages.SWITCH;

export type TEstimateTypeErrorObject = {
  oldValue: string;
  newValue: string;
  message: string | undefined;
};

export type TEstimateTypeError = Record<number, TEstimateTypeErrorObject> | undefined;

// workspace estimate scale: one six-level scale every project follows
export type TEstimateScaleTemplateKey =
  | "t_shirt_sizes"
  | "easy_to_hard"
  | "fibonacci"
  | "linear"
  | "squares"
  | "custom";

export interface IEstimateScaleLevel {
  key: number;
  name: string;
  description: string;
  kpi_points: number;
  kpi_percentage: number;
}

export interface IEstimateScaleTemplate {
  key: TEstimateScaleTemplateKey;
  title: string;
  /** null for custom: the scale picks its own type */
  type: "points" | "categories" | null;
  names: string[] | null;
}

export interface IEstimateScale {
  type: "points" | "categories";
  template: TEstimateScaleTemplateKey;
  levels: IEstimateScaleLevel[];
  /** oldest first: the points of each level for work starting on or after the date */
  points_versions: { effective_from: string; points: number[] }[];
  templates: IEstimateScaleTemplate[];
  is_admin: boolean;
  /** who may set work item estimates: everywhere for workspace admins, else these projects */
  can_estimate_all: boolean;
  can_estimate_project_ids: string[];
}

export type TEstimateScaleFormData = {
  template: TEstimateScaleTemplateKey;
  type: "points" | "categories";
  levels: { name: string; description: string }[];
};
