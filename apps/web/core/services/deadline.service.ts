import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TDelayCaseStatus =
  | "awaiting_justification"
  | "pending_lead"
  | "pending_director"
  | "pending_cto"
  | "pending_admin"
  | "approved"
  | "rejected"
  | "cancelled";

export type TDelayStep = "developer" | "team_lead" | "director" | "cto" | "admin";

export type TDelayDecision = {
  id: string;
  step: string;
  step_label: string;
  decision:
    | "opened"
    | "submitted"
    | "approved"
    | "returned"
    | "rejected"
    | "skipped"
    | "escalated"
    | "forwarded"
    | "reassigned"
    | "cancelled";
  /** the due date proposed at this step */
  date?: string | null;
  actor_id: string | null;
  actor_name: string;
  acting_as: string;
  acting_as_label: string;
  comment: string;
  justification: string;
  category: string;
  created_at: string;
};

export type TDeadlineChange = {
  id: string;
  issue_id: string | null;
  project_id: string | null;
  issue_identifier: string;
  issue_name: string;
  target_date: string | null;
  previous_date: string | null;
  requested_by: string | null;
  requested_by_name: string;
  reason: string;
  status: "approved" | "pending" | "rejected" | "superseded";
  decided_by: string | null;
  decided_by_name: string;
  decided_at: string | null;
  comment: string;
  /** "" for a plain change; handoff, rework or resume when set by a move between teamspaces */
  kind?: "" | "handoff" | "rework" | "resume";
  created_at: string;
  can_decide?: boolean;
};

export type TWorkStretch = {
  id: string;
  kind: "handoff" | "send_back" | "resume";
  at: string;
  by: string;
  from_state: string;
  to_state: string;
  teams: string[];
  due_date: string | null;
  requested_due_date: string | null;
  previous_due_date: string | null;
  previous_on_time: boolean | null;
  note: string;
};

export type TDelayCase = {
  id: string;
  project_id: string | null;
  issue_id: string | null;
  issue_identifier: string;
  issue_name: string;
  developer_id: string | null;
  developer_name: string;
  missed_date: string;
  status: TDelayCaseStatus;
  step: TDelayStep | null;
  step_label: string;
  /** the developer's teamspaces in the work item's project, shown instead of "Developer" */
  developer_teamspace?: string;
  /** the role the person decides with, labelled like the history ("Backend Team Lead") */
  acting_as_label?: string;
  is_open: boolean;
  justification: string;
  category: string;
  category_label: string;
  requested_date: string | null;
  return_count: number;
  current_approver_ids: string[];
  step_due_at: string | null;
  is_past_due: boolean;
  escalated_at: string | null;
  days_late: number;
  submitted_at: string | null;
  closed_at: string | null;
  created_at: string;
  can_submit?: boolean;
  can_decide?: boolean;
  can_return?: boolean;
  /** a director can send it to the project's CTO instead of deciding */
  can_forward?: boolean;
  /** approving now sets the due date (else it goes on to the next approver) */
  approve_is_final?: boolean;
  acting_as?: string | null;
  decisions?: TDelayDecision[];
  deadline_changes?: TDeadlineChange[];
};

export type TDelayCategoryOption = { key: string; label: string };

export type TApprovalsSummary = {
  enabled: boolean;
  show: boolean;
  waiting_on_me: number;
  to_justify: number;
  /** every open delay of theirs, whoever it waits on */
  my_open?: number;
  deadline_changes: number;
  badge: number;
  waiting_on_me_ids?: string[];
  to_justify_ids?: string[];
  deadline_change_ids?: string[];
  can_see_all: boolean;
  is_approver: boolean;
  is_admin?: boolean;
  categories: TDelayCategoryOption[];
};

/** deadline approvals are always on: `enabled_at` is when the workspace's deadlines started to count */
export type TDeadlineSetting = {
  enabled: boolean;
  enabled_at: string | null;
  step_days: number;
  /** working days a send-back's rework date starts at */
  rework_days: number;
  /** people outside teamspaces that send work back may too; their rework dates always need approval */
  others_can_send_back: boolean;
  /** days off the working days skip, besides weekends: a single day has `to` the same as `from` */
  days_off: TDayOff[];
  /** HH:MM: a due date without a due time is due then */
  default_due_time: string;
  /** when team leads and directors hear who in their teamspace became idle */
  idle_alert_time?: string;
};

/** a day off or a range of them, as YYYY-MM-DD */
export type TDayOff = { from: string; to: string };

export type TWorkItemDeadline = {
  enabled: boolean;
  is_overdue: boolean;
  /** late and its delay not decided yet: the viewer (below director) can't move its state */
  state_locked?: boolean;
  /** the item's open case the viewer may look at */
  open_case_id?: string | null;
  /** who set the current due date, when only their rank (or above) may change it */
  locked_by?: { id: string; name: string; rank: string; can_change: boolean } | null;
  /** the viewer can ask for a new date now (an overdue work item of theirs without an open case) */
  can_request: boolean;
  approved_deadline: string | null;
  /** the approved deadline moved on by the days the work item was on hold (time on hold doesn't count) */
  deadline_after_holds?: string | null;
  /** on hold now: not late while it waits */
  is_on_hold?: boolean;
  target_date: string | null;
  can_approve_deadlines: boolean;
  changes: TDeadlineChange[];
  cases: TDelayCase[];
  categories: TDelayCategoryOption[];
  /** times it was sent back for rework */
  sent_back?: number;
  stretches?: TWorkStretch[];
  /** the state the viewer can send it back to (its last hand-over's) */
  send_back_to?: { id: string; name: string } | null;
  /** sent back: its start and due date wait for the team lead */
  dates_needed?: boolean;
  can_set_dates?: boolean;
};

export type TDeadlineStats = {
  delivered: number;
  on_time: number;
  late: number;
  open_cases: number;
  justified: number;
  unjustified: number;
  days_late: number;
  /** times work was sent back to them for rework */
  sent_back?: number;
  on_time_rate: number | null;
  average_days_late: number;
};

export type TDeadlineMetrics = {
  enabled: boolean;
  metrics: {
    window_days: number;
    totals: TDeadlineStats & { overdue_now: number };
    cases_by_step: Partial<Record<TDelayCaseStatus, number>>;
    by_person: (TDeadlineStats & { id: string; name: string })[];
    by_teamspace: (TDeadlineStats & { name: string })[];
    by_project: (TDeadlineStats & { id: string; name: string })[];
    approver_turnaround: { id: string; name: string; decisions: number; average_hours: number }[];
  };
  organization: {
    total_employees: number;
    member_ids?: string[];
    levels: number;
    categories: { key: string; label: string; count: number; member_ids: string[] }[];
    /** each person's teamspaces, shown instead of "Developer" */
    teamspaces?: Record<string, string[]>;
    /** the teamspaces each team lead leads ("Backend Team Lead") */
    led_teamspaces?: Record<string, string[]>;
  };
};

/** one page of an Approvals tab */
export type TDelayCasePage = {
  cases: TDelayCase[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
};

export type TApprovalsTab = "waiting" | "mine" | "decided" | "all";

export class DeadlineService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    try {
      const response = await promise;
      return response?.data;
    } catch (error) {
      throw (error as { response?: { data?: unknown } })?.response?.data;
    }
  }

  summary(workspaceSlug: string): Promise<TApprovalsSummary> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/approvals/summary/`));
  }

  listCases(workspaceSlug: string, tab: TApprovalsTab, filters: Record<string, string> = {}): Promise<TDelayCasePage> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/delay-cases/`, { params: { tab, ...filters } }));
  }

  getCase(workspaceSlug: string, caseId: string): Promise<TDelayCase> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/delay-cases/${caseId}/`));
  }

  submit(
    workspaceSlug: string,
    caseId: string,
    data: { justification: string; category: string; requested_date?: string | null }
  ): Promise<TDelayCase> {
    return this.unwrap(this.post(`/api/workspaces/${workspaceSlug}/delay-cases/${caseId}/submit/`, data));
  }

  decide(
    workspaceSlug: string,
    caseId: string,
    data: { decision: "approve" | "return" | "reject" | "forward"; comment: string; date?: string | null }
  ): Promise<TDelayCase> {
    return this.unwrap(this.post(`/api/workspaces/${workspaceSlug}/delay-cases/${caseId}/decide/`, data));
  }

  listDeadlineChanges(workspaceSlug: string): Promise<{ changes: TDeadlineChange[] }> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/deadline-changes/`));
  }

  decideDeadlineChange(
    workspaceSlug: string,
    changeId: string,
    data: { decision: "approve" | "reject"; comment: string }
  ): Promise<TDeadlineChange> {
    return this.unwrap(this.post(`/api/workspaces/${workspaceSlug}/deadline-changes/${changeId}/decide/`, data));
  }

  workItemDeadline(workspaceSlug: string, projectId: string, issueId: string): Promise<TWorkItemDeadline> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/deadline/`));
  }

  /** an assignee of an overdue work item opens their case now; the case's id */
  requestNewDate(workspaceSlug: string, projectId: string, issueId: string): Promise<{ case_id: string }> {
    return this.unwrap(
      this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/deadline/request/`)
    );
  }

  getSetting(workspaceSlug: string): Promise<TDeadlineSetting> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/deadline-settings/`));
  }

  updateSetting(workspaceSlug: string, data: Partial<TDeadlineSetting>): Promise<TDeadlineSetting> {
    return this.unwrap(this.patch(`/api/workspaces/${workspaceSlug}/deadline-settings/`, data));
  }

  metrics(workspaceSlug: string): Promise<TDeadlineMetrics> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/deadline-metrics/`));
  }

  /** the cases and their history: an Excel workbook (Cases and History sheets) or a CSV of every decision */
  exportUrl(workspaceSlug: string, file: "xlsx" | "csv" = "xlsx"): string {
    return `${API_BASE_URL}/api/workspaces/${workspaceSlug}/delay-cases/export/${file === "xlsx" ? "?file=xlsx" : ""}`;
  }
}

export const deadlineService = new DeadlineService();
