import type { TIssuePriorities } from "../issues";
import type { TStateGroups } from "../state";

export type TReleaseStatus = "unreleased" | "released" | "cancelled";

export type TProjectReleaseProgress = {
  total_issues: number;
  completed_issues: number;
  cancelled_issues: number;
  pending_issues: number;
  /** completed work items as a whole percentage of the scope */
  progress: number;
};

export interface IProjectRelease extends TProjectReleaseProgress {
  id: string;
  name: string;
  description_html: string;
  status: TReleaseStatus;
  tag: string;
  target_date: string | null;
  actual_date: string | null;
  lead_id: string | null;
  label_ids: string[];
  sort_order: number;
  project_id: string;
  workspace_id: string;
  created_by: string | null;
  created_at: string;
  updated_at: string;
  /** only present on the detail response */
  changelog_html?: string;
}

export type TProjectReleaseFormData = {
  name: string;
  description_html?: string;
  status?: TReleaseStatus;
  tag?: string;
  target_date?: string | null;
  actual_date?: string | null;
  lead_id?: string | null;
  label_ids?: string[];
};

export interface IProjectReleaseIssue {
  id: string;
  name: string;
  sequence_id: number;
  project_id: string;
  project__identifier: string;
  state_id: string | null;
  state__group: TStateGroups | null;
  priority: TIssuePriorities | null;
  target_date: string | null;
  completed_at: string | null;
  assignee_ids: string[];
  label_ids: string[];
}

export type TProjectReleaseChangelog = {
  id: string;
  changelog_html: string;
  updated_at: string;
};

/** { issue_id: release_id[] } for one project */
export type TProjectReleaseIssueMap = Record<string, string[]>;
