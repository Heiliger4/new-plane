/** QA test management: services, test cases, test runs, results and evidence (Project → QA). */

/**
 * A result value's key. Each project edits its own list (TQaResultValue); the built-in keys are not_executed, passed,
 * passed_remark, failed, blocked_t, blocked_c, blocked_f, blocked_n, deferred and na.
 */
export type TQaResult = string;

export type TQaCountsAs = "passed" | "failed" | "blocked" | "executed" | "not_run";

export type TQaTone = "green" | "red" | "amber" | "blue" | "purple" | "gray";

/** A result a QA can record, from the project's QA settings. */
export type TQaResultValue = {
  id: string;
  key: TQaResult;
  label: string;
  description: string;
  counts_as: TQaCountsAs;
  tone: TQaTone;
  shortcut: string;
  sort_order: number;
  /** cannot be deleted nor count as something else (Passed, Failed, Not run) */
  protected: boolean;
  /** how many results, in every run, use it */
  usage: number;
};

export type TQaResultValueFormData = Pick<TQaResultValue, "label" | "description" | "counts_as" | "tone" | "shortcut">;

export type TQaDefectStatusKind =
  | "open"
  | "in_progress"
  | "ready_for_test"
  | "failed"
  | "passed"
  | "blocked"
  | "closed";

/** A step of a defect's life, from the project's QA settings. */
export type TQaDefectStatus = {
  id: string;
  name: string;
  description: string;
  kind: TQaDefectStatusKind;
  color: string;
  is_default: boolean;
  sort_order: number;
  /** how many defects are at it */
  usage: number;
  /** the teamspaces it is for: they move issues to it, and only they see it (empty: everyone) */
  set_team_ids: string[];
  /** who may change an issue while it is at it (empty: everyone) */
  edit_team_ids: string[];
};

export type TQaDefectStatusFormData = Pick<TQaDefectStatus, "name" | "description" | "kind" | "color" | "is_default"> &
  Partial<Pick<TQaDefectStatus, "set_team_ids" | "edit_team_ids">>;

export type TQaStatusRef = { id: string; name: string; color: string; kind: TQaDefectStatusKind };

export type TQaStatusChange = {
  id: string;
  from_name: string;
  to_name: string;
  to_color: string | null;
  note: string;
  actor_id: string | null;
  created_at: string;
};

/** A severity key of the workspace (its own list; built in: critical, major, minor, ui), or empty. */
export type TQaCategory = string;

export type TQaOptionKind = "severity" | "priority" | "label";

export type TQaIssuePriority = "urgent" | "high" | "medium" | "low" | "none";

/** A severity, priority or label from the workspace's QA settings, with its colour. */
export type TQaOption = {
  id: string;
  kind: TQaOptionKind;
  key: string;
  name: string;
  color: string;
  sort_order: number;
  /** severity: a bug of it needs evidence when the evidence rule goes by severity */
  needs_evidence: boolean;
  /** priority: the work item priority a bug of it gets */
  issue_priority: TQaIssuePriority;
  /** how many cases and bugs use it (severity, priority) */
  usage: number;
};

export type TQaOptionFormData = Pick<TQaOption, "name" | "color" | "needs_evidence" | "issue_priority">;

export type TQaRunStatus = "planned" | "active" | "closed";

export type TQaRunScope = "all" | "not_passed" | "smoke";

export type TQaCounts = {
  total: number;
  executed: number;
  passed: number;
  failed: number;
  blocked: number;
  deferred: number;
  not_applicable: number;
  not_run: number;
  passed_remark: number;
  /** blocked results by their result key */
  blocked_reasons: Record<string, number>;
  /** every result by its key */
  by_result: Record<string, number>;
  executed_pct: number;
  pass_rate: number;
};

export type TQaSection = { id: string; name: string; sort_order: number };

/** A module under test (one workbook, e.g. BPS or CPS): holds services and has its own test runs. */
export type TQaModule = {
  id: string;
  name: string;
  description: string;
  sort_order: number;
  service_count: number;
  case_count: number;
  current_run: { id: string; name: string; status: TQaRunStatus; counts: TQaCounts | null } | null;
};

export type TQaService = {
  id: string;
  module_id: string;
  name: string;
  remark: string;
  source_tab: string;
  sort_order: number;
  case_count: number | null;
  sections?: TQaSection[];
  counts?: TQaCounts;
  /** in the chosen run: its QAs (most cases first) and how many of its cases each has */
  qa_ids?: string[];
  qa_case_counts?: Record<string, number>;
};

export type TQaTestCase = {
  id: string;
  key: string;
  service_id: string;
  section_id: string | null;
  number: number;
  title: string;
  category: TQaCategory;
  automation: boolean;
  is_smoke: boolean;
  // only on the detail
  description?: string;
  precondition?: string;
  steps?: string;
  expected_result?: string;
  sort_order?: number;
  /** the detail: its service's module and name */
  module_id?: string | null;
  service_name?: string;
};

export type TQaTestCaseFormData = {
  service_id?: string;
  section_id?: string | null;
  title: string;
  description?: string;
  category?: TQaCategory;
  automation?: boolean;
  precondition?: string;
  steps?: string;
  expected_result?: string;
  is_smoke?: boolean;
};

export type TQaTestRun = {
  id: string;
  module_id: string;
  name: string;
  status: TQaRunStatus;
  scope: TQaRunScope;
  source_run_id: string | null;
  build: string;
  environment: string;
  /** the platform it tests on (Android, iOS, Browser ...), or "" */
  platform: string;
  started_at: string | null;
  closed_at: string | null;
  created_at: string;
  counts: TQaCounts | null;
  qa_ids: string[];
};

export type TQaTestRunFormData = {
  module_id: string;
  name: string;
  scope: TQaRunScope;
  source_run_id?: string | null;
  build?: string;
  environment?: string;
  /** one run is made for each platform */
  platforms?: string[];
  start?: boolean;
  /** several QAs split the service's cases in order */
  /** case_ids: exactly the cases of the service the run takes (without it, the scope decides) */
  services: { service_id: string; assigned_qa_ids: string[]; case_ids?: string[] }[];
};

export type TQaTestResult = {
  id: string;
  run_id: string;
  case: TQaTestCase;
  result: TQaResult;
  remark: string;
  assigned_qa_id: string | null;
  executed_by_id: string | null;
  executed_at: string | null;
  issue: { id: string; sequence_id: number; name: string; state_id: string | null } | null;
  evidence_count: number | null;
  /** the bug raised from this failed case, with its defect status */
  bug: {
    id: string;
    key: string;
    title: string;
    status: TQaStatusRef | null;
    reported_by_id: string | null;
    assignee_ids: string[];
    severity: string;
    priority: string;
  } | null;
};

export type TQaEvidence = {
  id: string;
  kind: "jam" | "image";
  url: string;
  asset_id: string | null;
  /** an image: where to show it (relative to the API) */
  image_url?: string | null;
  caption: string;
  created_at: string;
  created_by_id: string | null;
};

export type TQaRunSummary = {
  run_id: string;
  totals: TQaCounts;
  services: ({ service_id: string; name: string; remark: string; qa_ids: string[] } & TQaCounts)[];
  qa: ({ assigned_qa_id: string | null } & TQaCounts)[];
  attention: { failed_without_bug: number; failed_without_evidence: number; services_not_started: number };
};

export type TQaSettings = {
  case_id_prefix: string;
  /** "Add to defect" on work items: shown when on */
  defect_from_work_item: boolean;
  /** ...in these states of the project (none: every state) */
  defect_from_work_item_state_ids: string[];
  bug_time_tracking: boolean;
  evidence_jam_enabled: boolean;
  evidence_play_inline: boolean;
  evidence_images_enabled: boolean;
  evidence_image_max_mb: number;
  evidence_images_per_case: number;
  evidence_required: "never" | "critical_major" | "every";
  evidence_carry_to_bug: boolean;
  required_bug_fields: string[];
  /** where builds are tested (UAT, QA, Staging ...): runs and bugs pick from this list */
  environments: string[];
  /** where it is tested (Android, iOS, Browser ...): a run is made for each platform chosen */
  platforms: string[];
};

/** The QA rules a workspace sets for all its projects (Workspace settings → QA testing). */
export type TQaWorkspaceSettings = Omit<
  TQaSettings,
  "case_id_prefix" | "defect_from_work_item" | "defect_from_work_item_state_ids"
>;

export type TQaImportService = {
  tab: string;
  name: string;
  columns: string[];
  warnings: string[];
  qa_names: string[];
  cases: number;
  with_result: number;
  sections: number;
};

export type TQaImportPreview = {
  services: TQaImportService[];
  skipped_tabs: string[];
  qa_names: { name: string; cases: number }[];
  totals: { services: number; cases: number; with_result: number; warnings: number };
};

export type TQaImportOptions = {
  module_id: string;
  tabs: string[] | null;
  names: Record<string, string>;
  qa_users: Record<string, string>;
  run_name: string;
};

export type TQaImportResult = {
  services_created: number;
  services_updated: number;
  cases_created: number;
  cases_updated: number;
  results: number;
  run_id?: string;
  module_id: string;
};

/** A case's result in a run, with what the defect page needs. */
export type TQaTestResultDetail = TQaTestResult & {
  run: { id: string; name: string; status: TQaRunStatus; module_id: string };
  service_name: string;
  bug_id: string | null;
};

/** A bug raised from QA: a work item of the project with its QA details. */
/** A kind of issue the workspace tracks (QA, Security, Call center, its own), with its own settings and lists. */
export type TQaTracker = {
  id: string;
  key: string;
  name: string;
  /** shown before an issue's number, like SEC-3 */
  prefix: string;
  description: string;
  color: string;
  has_test_cases: boolean;
  /** a help desk (Call center): inbox with queues and SLA timers, ticket conversations, macros and a FAQ */
  is_helpdesk?: boolean;
  /** the help desk's first-response and resolve times in minutes, by priority key */
  sla?: Record<string, { first_response?: number; resolve?: number }>;
  /** the teamspaces that work it: it is on in every project where one of them is enabled */
  team_ids: string[];
  /** per tab, the teamspaces that may view and edit it; an empty list is every project member */
  permissions: Partial<Record<TQaTab, { view: string[]; edit: string[] }>>;
  sort_order: number;
  /** workspace list: how many issues and test case services it holds */
  issue_count?: number;
  service_count?: number;
  /** project list: whether the project uses it */
  enabled?: boolean;
  /** project list: on or off by its teamspaces, not by hand */
  by_teamspace?: boolean;
  /** project list: what the current person may see and change in each of its tabs */
  access?: Partial<Record<TQaTab, { view: boolean; edit: boolean }>>;
};

/** The tabs of a tracker; one without test cases has only issues and report. */
export type TQaTab = "overview" | "cases" | "runs" | "issues" | "report" | "intake";

export type TQaTrackerFormData = Pick<
  TQaTracker,
  "name" | "prefix" | "description" | "color" | "has_test_cases" | "team_ids" | "is_helpdesk" | "sla"
> & { permissions?: TQaTracker["permissions"] };

/** An issue of a tracker (a QA bug, a security finding ...): kept in the tracker, not a work item. Shown as BUG-12. */
export type TQaBug = {
  id: string;
  key: string;
  tracker_id: string;
  number: number;
  title: string;
  description: string;
  assignee_ids: string[];
  /** keys of the workspace's QA labels */
  labels: string[];
  /** bugs raised before QA kept its own were work items: that work item, for reference */
  issue: { id: string; key: string; sequence_id: number } | null;
  module_id: string | null;
  service_id: string | null;
  service_name: string;
  /** "test_case": raised from a failed case; "exploratory": found outside the test cases */
  source: "test_case" | "exploratory";
  case: { run_id: string; run_name: string; case_id: string; key: string; title: string } | null;
  severity: TQaCategory;
  /** the QA priority key (the work item has the matching priority) */
  priority: string;
  status: TQaStatusRef | null;
  found_in_build: string;
  /** a help desk ticket: who called, how, and their account */
  caller_name?: string;
  caller_phone?: string;
  caller_channel?: string;
  caller_account?: string;
  environment: string;
  steps: string;
  expected_result: string;
  actual_result: string;
  reported_by_id: string | null;
  /** the teamspace that has it now (QA while tested, a dev teamspace while fixed): the first of team_ids */
  team_id?: string | null;
  /** every teamspace it is assigned to */
  team_ids?: string[];
  /** the detail: what the person may do by the tracker's workflow */
  can_change?: boolean;
  allowed_status_ids?: string[];
  created_at: string;
  updated_at: string;
  evidence: TQaEvidence[];
  /** raised from a work item (Add to defect): that work item */
  source_issue: { id: string; key: string; name: string } | null;
  /** the test cases it covers, when raised from a work item */
  cases: { id: string; key: string; title: string; service_id: string }[];
  /** the status changes, oldest first (the detail only) */
  history?: TQaStatusChange[];
  /** after a status change: the retest also changed the case's result */
  case_updated?: boolean;
};

export type TQaBugFormData = {
  run_id?: string | null;
  case_id?: string | null;
  module_id?: string | null;
  service_id?: string | null;
  name: string;
  description: string;
  steps: string;
  expected_result: string;
  actual_result: string;
  severity: TQaCategory;
  /** a QA priority key of the workspace */
  priority: string;
  assignee_ids: string[];
  /** the teamspaces that have it (QA, Backend ...): the assignees come from them */
  team_ids?: string[];
  /** a new issue: the status it starts at (the tracker's default when not sent) */
  status_id?: string | null;
  /** keys of the workspace's QA labels */
  labels: string[];
  found_in_build: string;
  /** a help desk ticket: who called, how, and their account */
  caller_name?: string;
  caller_phone?: string;
  caller_channel?: string;
  caller_account?: string;
  environment: string;
  evidence_urls: string[];
  /** images uploaded as evidence (file asset ids) */
  evidence_asset_ids?: string[];
  /** Add to defect: the work item it is raised from */
  source_issue_id?: string | null;
  /** the work item only linked from the tracker's form (its state isn't checked) */
  link_only?: boolean;
  /** Add to defect: the service's test cases it covers */
  case_ids?: string[];
};

/** The report of a tracker's issues in a project: open and resolved, by each list, and per week. */
export type TQaIssuesReportRow = { key: string; name: string; color: string; count: number; open: number };
export type TQaIssuesReport = {
  tracker_id: string;
  module_id: string | null;
  total: number;
  open: number;
  resolved: number;
  unassigned_open: number;
  opened_last_7_days: number;
  resolved_last_7_days: number;
  average_open_age_days: number;
  oldest_open_age_days: number;
  by_status: { id: string | null; name: string; color: string; kind: string; count: number }[];
  by_severity: TQaIssuesReportRow[];
  by_priority: TQaIssuesReportRow[];
  by_assignee: { user_id: string; count: number; open: number }[];
  unassigned: { count: number; open: number };
  by_module: { id: string | null; name: string; count: number; open: number }[];
  by_environment: { name: string; count: number }[];
  /** the last eight weeks, oldest first; start is the Monday */
  weeks: { start: string; opened: number; resolved: number }[];
};

/** Every tracker of a project at a glance: its issues, and what its latest runs have tested. */
export type TQaTrackersReportRow = {
  tracker: { id: string; name: string; color: string; prefix: string; has_test_cases: boolean };
  issues: { total: number; open: number; resolved: number; by_severity: TQaIssuesReportRow[] };
  /** trackers with test cases: each case by its latest result across the runs, and the latest run of each module */
  tests: {
    cases: number;
    runs: { id: string; name: string; module: string; status: string; counts: TQaCounts }[];
    totals: TQaCounts;
  } | null;
};

/** A work item sent to a tracker to be tested: its Intake. */
export type TQaRequestStatus = "pending" | "accepted" | "declined" | "done";
export type TQaRequest = {
  id: string;
  tracker: { id: string; name: string; color: string };
  issue: { id: string; key: string; name: string; state: { name: string; color: string; group: string } | null };
  note: string;
  status: TQaRequestStatus;
  module: { id: string; name: string } | null;
  service: { id: string; name: string } | null;
  assigned_qa_id: string | null;
  due_date: string | null;
  requested_by_id: string | null;
  created_at: string;
  decided_by_id: string | null;
  decided_at: string | null;
  decision_note: string;
  outcome: "" | "passed" | "failed" | "blocked";
  outcome_note: string;
  run: { id: string; name: string; status: TQaRunStatus } | null;
  /** the test case it became (in its service's "From intake" section) */
  case: { id: string; number: number } | null;
  tested_at: string | null;
};
export type TQaRequestAction =
  | {
      action: "accept";
      module_id: string;
      service_id?: string | null;
      run_id?: string | null;
      assigned_qa_id?: string | null;
      due_date?: string | null;
      note?: string;
    }
  | { action: "decline"; note?: string }
  | { action: "done"; outcome: "passed" | "failed" | "blocked"; note?: string; run_id?: string | null }
  | { action: "reopen" };
export type TQaIntakeTracker = { id: string; name: string; color: string; decides: boolean };

/** A help desk ticket's timers: when its first reply and its resolution are due, and how close it is. */
export type TQaSla = {
  first_response_due: string | null;
  resolve_due: string | null;
  due_at: string | null;
  state: "ok" | "warn" | "breached" | "met" | null;
};

export type TQaHelpdeskQueue = "open" | "unassigned" | "mine" | "urgent" | "breaching" | "solved" | "all";

export type TQaTicket = {
  id: string;
  key: string;
  title: string;
  priority: string;
  status: TQaStatusRef | null;
  solved: boolean;
  assignee_ids: string[];
  caller_name: string;
  caller_channel: string;
  caller_phone: string;
  /** a reply has gone to the caller */
  replied: boolean;
  created_at: string;
  updated_at: string;
  sla: TQaSla;
};

export type TQaInbox = { counts: Record<TQaHelpdeskQueue, number>; tickets: TQaTicket[] };

export type TQaTicketMessage = {
  id: string;
  kind: "reply" | "note";
  body: string;
  created_at: string;
  created_by_id: string | null;
};

export type TQaTicketThread = {
  messages: TQaTicketMessage[];
  sla: TQaSla;
  solved: boolean;
  /** the caller's other tickets (same phone or account) */
  caller_tickets: { id: string; key: string; title: string; status: TQaStatusRef | null; created_at: string }[];
};

/** A saved help desk answer: its text, and the status and priority it sets. */
export type TQaMacro = {
  id: string;
  name: string;
  kind: "reply" | "note";
  body: string;
  status_id: string | null;
  priority: string;
  sort_order: number;
};

export type TQaFaq = {
  id: string;
  question: string;
  answer: string;
  /** the group it shows under; empty is Other */
  topic: string;
  /** how often an agent put the answer in a reply */
  use_count: number;
  sort_order: number;
  updated_at: string;
};
