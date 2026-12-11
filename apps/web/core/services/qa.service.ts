import { API_BASE_URL } from "@plane/constants";
import type {
  TQaFaq,
  TQaHelpdeskQueue,
  TQaInbox,
  TQaMacro,
  TQaTicketThread,
  TQaBug,
  TQaIntakeTracker,
  TQaIssuesReport,
  TQaRequest,
  TQaRequestAction,
  TQaTrackersReportRow,
  TQaBugFormData,
  TQaDefectStatus,
  TQaDefectStatusFormData,
  TQaResultValue,
  TQaResultValueFormData,
  TQaTestResultDetail,
  TQaEvidence,
  TQaImportOptions,
  TQaImportPreview,
  TQaImportResult,
  TQaModule,
  TQaOption,
  TQaOptionFormData,
  TQaOptionKind,
  TQaResult,
  TQaRunSummary,
  TQaSection,
  TQaService,
  TQaSettings,
  TQaTestCase,
  TQaTestCaseFormData,
  TQaTestResult,
  TQaTestRun,
  TQaTestRunFormData,
  TQaTracker,
  TQaTrackerFormData,
  TQaWorkspaceSettings,
} from "@plane/types";
import { APIService } from "@/services/api.service";

export type TQaResultFilters = { service?: string; result?: string; qa?: string; search?: string };

/**
 * Client for QA test management (`/projects/:projectId/qa/`).
 */
export class QaService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  // the tracker the project pages work in, sent with every project request (the Issue tracker's switcher sets it)
  private tracker: string | undefined;

  setTracker(trackerId: string | undefined) {
    this.tracker = trackerId;
  }

  private url(workspaceSlug: string, projectId: string, suffix = "") {
    const base = `/api/workspaces/${workspaceSlug}/projects/${projectId}/qa/${suffix}`;
    if (!this.tracker || suffix.startsWith("trackers/")) return base;
    return `${base}${base.includes("?") ? "&" : "?"}tracker=${this.tracker}`;
  }

  /** a workspace list or rule of one tracker */
  private wsTrackerUrl(workspaceSlug: string, suffix: string, tracker: string) {
    return `/api/workspaces/${workspaceSlug}/qa/${suffix}${suffix.includes("?") ? "&" : "?"}tracker=${tracker}`;
  }

  /** What a workspace sets for QA in all its projects (`/workspaces/:slug/qa/`). */
  private wsUrl(workspaceSlug: string, suffix = "") {
    return `/api/workspaces/${workspaceSlug}/qa/${suffix}`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  // settings
  getSettings(workspaceSlug: string, projectId: string): Promise<TQaSettings> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, "settings/")));
  }

  updateSettings(workspaceSlug: string, projectId: string, data: Partial<TQaSettings>): Promise<TQaSettings> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, "settings/"), data));
  }

  // the workspace's QA rules
  getWorkspaceSettings(workspaceSlug: string, tracker: string): Promise<TQaWorkspaceSettings> {
    return this.unwrap(this.get(this.wsTrackerUrl(workspaceSlug, "settings/", tracker)));
  }

  updateWorkspaceSettings(
    workspaceSlug: string,
    tracker: string,
    data: Partial<TQaWorkspaceSettings>
  ): Promise<TQaWorkspaceSettings> {
    return this.unwrap(this.patch(this.wsTrackerUrl(workspaceSlug, "settings/", tracker), data));
  }

  // the workspace's trackers
  listTrackers(workspaceSlug: string): Promise<TQaTracker[]> {
    return this.unwrap(this.get(this.wsUrl(workspaceSlug, "trackers/")));
  }

  createTracker(workspaceSlug: string, data: TQaTrackerFormData): Promise<TQaTracker[]> {
    return this.unwrap(this.post(this.wsUrl(workspaceSlug, "trackers/"), data));
  }

  updateTracker(workspaceSlug: string, trackerId: string, data: Partial<TQaTrackerFormData>): Promise<TQaTracker[]> {
    return this.unwrap(this.patch(this.wsUrl(workspaceSlug, `trackers/${trackerId}/`), data));
  }

  deleteTracker(workspaceSlug: string, trackerId: string): Promise<TQaTracker[]> {
    return this.unwrap(this.delete(this.wsUrl(workspaceSlug, `trackers/${trackerId}/`)));
  }

  orderTrackers(workspaceSlug: string, ids: string[]): Promise<TQaTracker[]> {
    return this.unwrap(this.post(this.wsUrl(workspaceSlug, "trackers/order/"), { ids }));
  }

  /** The workspace's trackers, each marked whether the project uses it. */
  listProjectTrackers(workspaceSlug: string, projectId: string): Promise<TQaTracker[]> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, "trackers/")));
  }

  setProjectTrackers(workspaceSlug: string, projectId: string, trackerIds: string[]): Promise<TQaTracker[]> {
    return this.unwrap(this.put(this.url(workspaceSlug, projectId, "trackers/"), { tracker_ids: trackerIds }));
  }

  // result values (the workspace's list, edited in Workspace settings → QA testing)
  listResultValues(workspaceSlug: string, tracker: string): Promise<TQaResultValue[]> {
    return this.unwrap(this.get(this.wsTrackerUrl(workspaceSlug, "result-values/", tracker)));
  }

  createResultValue(workspaceSlug: string, tracker: string, data: TQaResultValueFormData): Promise<TQaResultValue[]> {
    return this.unwrap(this.post(this.wsTrackerUrl(workspaceSlug, "result-values/", tracker), data));
  }

  updateResultValue(
    workspaceSlug: string,
    valueId: string,
    data: Partial<TQaResultValueFormData>
  ): Promise<TQaResultValue[]> {
    return this.unwrap(this.patch(this.wsUrl(workspaceSlug, `result-values/${valueId}/`), data));
  }

  /** replaceWith: the key the results using it change to (needed when any do) */
  deleteResultValue(workspaceSlug: string, valueId: string, replaceWith?: string): Promise<TQaResultValue[]> {
    const query = replaceWith ? `?replace_with=${encodeURIComponent(replaceWith)}` : "";
    return this.unwrap(this.delete(this.wsUrl(workspaceSlug, `result-values/${valueId}/${query}`)));
  }

  orderResultValues(workspaceSlug: string, tracker: string, ids: string[]): Promise<TQaResultValue[]> {
    return this.unwrap(this.post(this.wsTrackerUrl(workspaceSlug, "result-values/order/", tracker), { ids }));
  }

  // severities, priorities and labels (each tracker's lists)
  listOptions(workspaceSlug: string, kind: TQaOptionKind, tracker: string): Promise<TQaOption[]> {
    return this.unwrap(this.get(this.wsTrackerUrl(workspaceSlug, `options/?kind=${kind}`, tracker)));
  }

  createOption(
    workspaceSlug: string,
    tracker: string,
    kind: TQaOptionKind,
    data: Partial<TQaOptionFormData>
  ): Promise<TQaOption[]> {
    return this.unwrap(this.post(this.wsTrackerUrl(workspaceSlug, "options/", tracker), { ...data, kind }));
  }

  updateOption(workspaceSlug: string, optionId: string, data: Partial<TQaOptionFormData>): Promise<TQaOption[]> {
    return this.unwrap(this.patch(this.wsUrl(workspaceSlug, `options/${optionId}/`), data));
  }

  /** replaceWith: the key the cases and bugs using it change to (needed when any do) */
  deleteOption(workspaceSlug: string, optionId: string, replaceWith?: string): Promise<TQaOption[]> {
    const query = replaceWith ? `?replace_with=${encodeURIComponent(replaceWith)}` : "";
    return this.unwrap(this.delete(this.wsUrl(workspaceSlug, `options/${optionId}/${query}`)));
  }

  orderOptions(workspaceSlug: string, tracker: string, kind: TQaOptionKind, ids: string[]): Promise<TQaOption[]> {
    return this.unwrap(this.post(this.wsTrackerUrl(workspaceSlug, "options/order/", tracker), { kind, ids }));
  }

  // defect statuses (each tracker's list, edited in Workspace settings → Issue tracker)
  listDefectStatuses(workspaceSlug: string, tracker: string): Promise<TQaDefectStatus[]> {
    return this.unwrap(this.get(this.wsTrackerUrl(workspaceSlug, "defect-statuses/", tracker)));
  }

  createDefectStatus(
    workspaceSlug: string,
    tracker: string,
    data: TQaDefectStatusFormData
  ): Promise<TQaDefectStatus[]> {
    return this.unwrap(this.post(this.wsTrackerUrl(workspaceSlug, "defect-statuses/", tracker), data));
  }

  updateDefectStatus(
    workspaceSlug: string,
    statusId: string,
    data: Partial<TQaDefectStatusFormData>
  ): Promise<TQaDefectStatus[]> {
    return this.unwrap(this.patch(this.wsUrl(workspaceSlug, `defect-statuses/${statusId}/`), data));
  }

  /** replaceWith: the status id the defects at it move to (needed when any are) */
  deleteDefectStatus(workspaceSlug: string, statusId: string, replaceWith?: string): Promise<TQaDefectStatus[]> {
    const query = replaceWith ? `?replace_with=${replaceWith}` : "";
    return this.unwrap(this.delete(this.wsUrl(workspaceSlug, `defect-statuses/${statusId}/${query}`)));
  }

  orderDefectStatuses(workspaceSlug: string, tracker: string, ids: string[]): Promise<TQaDefectStatus[]> {
    return this.unwrap(this.post(this.wsTrackerUrl(workspaceSlug, "defect-statuses/order/", tracker), { ids }));
  }

  /** Change a bug's details (title is "name"). */
  updateBug(
    workspaceSlug: string,
    projectId: string,
    bugId: string,
    data: Partial<Omit<TQaBugFormData, "run_id" | "case_id" | "module_id" | "service_id" | "evidence_urls">>
  ): Promise<TQaBug> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, `bugs/${bugId}/`), data));
  }

  deleteBug(workspaceSlug: string, projectId: string, bugId: string): Promise<void> {
    return this.unwrap(this.delete(this.url(workspaceSlug, projectId, `bugs/${bugId}/`)));
  }

  /** Move a bug to another defect status, with an optional note. */
  updateBugStatus(
    workspaceSlug: string,
    projectId: string,
    bugId: string,
    statusId: string,
    note = ""
  ): Promise<TQaBug> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, `bugs/${bugId}/`), { status_id: statusId, note }));
  }

  // modules
  listModules(workspaceSlug: string, projectId: string): Promise<TQaModule[]> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, "modules/")));
  }

  // services and sections
  listServices(workspaceSlug: string, projectId: string, moduleId: string, runId?: string): Promise<TQaService[]> {
    return this.unwrap(
      this.get(this.url(workspaceSlug, projectId, "services/"), {
        params: runId ? { run: runId } : { module: moduleId },
      })
    );
  }

  createService(workspaceSlug: string, projectId: string, moduleId: string, name: string): Promise<TQaService> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "services/"), { name, module_id: moduleId }));
  }

  updateService(
    workspaceSlug: string,
    projectId: string,
    serviceId: string,
    data: Partial<Pick<TQaService, "name" | "remark">>
  ): Promise<TQaService> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, `services/${serviceId}/`), data));
  }

  deleteService(workspaceSlug: string, projectId: string, serviceId: string): Promise<void> {
    return this.unwrap(this.delete(this.url(workspaceSlug, projectId, `services/${serviceId}/`)));
  }

  createSection(workspaceSlug: string, projectId: string, serviceId: string, name: string): Promise<TQaSection> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, `services/${serviceId}/sections/`), { name }));
  }

  // cases
  listCases(workspaceSlug: string, projectId: string, serviceId?: string): Promise<TQaTestCase[]> {
    return this.unwrap(
      this.get(this.url(workspaceSlug, projectId, "cases/"), { params: serviceId ? { service: serviceId } : {} })
    );
  }

  /** Every case of a module, in service and case order. */
  listModuleCases(workspaceSlug: string, projectId: string, moduleId: string): Promise<TQaTestCase[]> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, "cases/"), { params: { module: moduleId } }));
  }

  getCase(workspaceSlug: string, projectId: string, caseId: string): Promise<TQaTestCase> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, `cases/${caseId}/`)));
  }

  createCase(workspaceSlug: string, projectId: string, data: TQaTestCaseFormData): Promise<TQaTestCase> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "cases/"), data));
  }

  updateCase(
    workspaceSlug: string,
    projectId: string,
    caseId: string,
    data: Partial<TQaTestCaseFormData>
  ): Promise<TQaTestCase> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, `cases/${caseId}/`), data));
  }

  deleteCase(workspaceSlug: string, projectId: string, caseId: string): Promise<void> {
    return this.unwrap(this.delete(this.url(workspaceSlug, projectId, `cases/${caseId}/`)));
  }

  // runs
  listRuns(workspaceSlug: string, projectId: string, moduleId: string): Promise<TQaTestRun[]> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, "runs/"), { params: { module: moduleId } }));
  }

  /** one run, or one per platform chosen: the first, with every run made in runs */
  createRun(
    workspaceSlug: string,
    projectId: string,
    data: TQaTestRunFormData
  ): Promise<TQaTestRun & { runs?: TQaTestRun[] }> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "runs/"), data));
  }

  updateRun(
    workspaceSlug: string,
    projectId: string,
    runId: string,
    data: Partial<Pick<TQaTestRun, "name" | "status" | "build" | "environment">> & {
      /** reassign the QA of these services in the run */
      services?: { service_id: string; assigned_qa_ids?: string[]; case_ids?: string[] }[];
    }
  ): Promise<TQaTestRun> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, `runs/${runId}/`), data));
  }

  deleteRun(workspaceSlug: string, projectId: string, runId: string): Promise<void> {
    return this.unwrap(this.delete(this.url(workspaceSlug, projectId, `runs/${runId}/`)));
  }

  getRunSummary(workspaceSlug: string, projectId: string, runId: string): Promise<TQaRunSummary> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, `runs/${runId}/summary/`)));
  }

  // results
  listResults(
    workspaceSlug: string,
    projectId: string,
    runId: string,
    filters: TQaResultFilters = {}
  ): Promise<TQaTestResult[]> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, `runs/${runId}/results/`), { params: filters }));
  }

  getResult(workspaceSlug: string, projectId: string, runId: string, caseId: string): Promise<TQaTestResultDetail> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, `runs/${runId}/results/${caseId}/`)));
  }

  updateResult(
    workspaceSlug: string,
    projectId: string,
    runId: string,
    caseId: string,
    data: { result?: TQaResult; remark?: string; assigned_qa_id?: string | null }
  ): Promise<TQaTestResult> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, `runs/${runId}/results/${caseId}/`), data));
  }

  /** an uploaded image as evidence on a case's result */
  addImageEvidence(
    workspaceSlug: string,
    projectId: string,
    runId: string,
    caseId: string,
    assetId: string
  ): Promise<TQaEvidence> {
    return this.unwrap(
      this.post(this.url(workspaceSlug, projectId, `runs/${runId}/results/${caseId}/evidence/`), { asset_id: assetId })
    );
  }

  // evidence
  listEvidence(workspaceSlug: string, projectId: string, runId: string, caseId: string): Promise<TQaEvidence[]> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, `runs/${runId}/results/${caseId}/evidence/`)));
  }

  addJamLink(
    workspaceSlug: string,
    projectId: string,
    runId: string,
    caseId: string,
    url: string
  ): Promise<TQaEvidence> {
    return this.unwrap(
      this.post(this.url(workspaceSlug, projectId, `runs/${runId}/results/${caseId}/evidence/`), { url })
    );
  }

  removeEvidence(
    workspaceSlug: string,
    projectId: string,
    runId: string,
    caseId: string,
    evidenceId: string
  ): Promise<void> {
    return this.unwrap(
      this.delete(this.url(workspaceSlug, projectId, `runs/${runId}/results/${caseId}/evidence/${evidenceId}/`))
    );
  }

  // bugs (work items with QA details)
  /** The tracker's issues: of one module (or all, without one); source "exploratory" for those with no test case. */
  // intake: work items sent to a tracker to be tested
  listRequests(
    workspaceSlug: string,
    projectId: string,
    params: { status?: string; issue?: string } = {}
  ): Promise<TQaRequest[]> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, "requests/"), { params }));
  }

  sendToQa(
    workspaceSlug: string,
    projectId: string,
    data: { issue_id: string; tracker_id: string; note?: string }
  ): Promise<TQaRequest> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "requests/"), data));
  }

  updateRequest(
    workspaceSlug: string,
    projectId: string,
    requestId: string,
    data: TQaRequestAction
  ): Promise<TQaRequest> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, `requests/${requestId}/`), data));
  }

  intakeTrackers(workspaceSlug: string, projectId: string): Promise<TQaIntakeTracker[]> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/qa/intake-trackers/`));
  }

  /** every tracker of the project at a glance */
  trackersReport(workspaceSlug: string, projectId: string): Promise<TQaTrackersReportRow[]> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/qa/trackers-report/`));
  }

  /** the report of the current tracker's issues, for the whole project or one module */
  issuesReport(workspaceSlug: string, projectId: string, moduleId?: string): Promise<TQaIssuesReport> {
    return this.unwrap(
      this.get(this.url(workspaceSlug, projectId, "issues-report/"), {
        params: moduleId ? { module: moduleId } : undefined,
      })
    );
  }

  listBugs(workspaceSlug: string, projectId: string, moduleId?: string, source?: "exploratory"): Promise<TQaBug[]> {
    return this.unwrap(
      this.get(this.url(workspaceSlug, projectId, "bugs/"), {
        params: { ...(moduleId ? { module: moduleId } : {}), ...(source ? { source } : {}) },
      })
    );
  }

  getBug(workspaceSlug: string, projectId: string, bugId: string): Promise<TQaBug> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, `bugs/${bugId}/`)));
  }

  createBug(workspaceSlug: string, projectId: string, data: TQaBugFormData): Promise<TQaBug> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "bugs/"), data));
  }

  /** the defects raised from a work item (Add to defect), in every tracker */
  listWorkItemDefects(workspaceSlug: string, projectId: string, issueId: string): Promise<TQaBug[]> {
    return this.unwrap(
      this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/qa/work-items/${issueId}/defects/`)
    );
  }

  /** each work item's defects (only those with any): own raised from it, total with its sub-work items' */
  getWorkItemDefectCounts(
    workspaceSlug: string,
    projectId: string
  ): Promise<Record<string, { own: number; total: number }>> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/qa/work-items/defect-counts/`));
  }

  // template and export (.xlsx downloads)
  downloadTemplate(workspaceSlug: string, projectId: string): Promise<Blob> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, "import/template/"), { responseType: "blob" }));
  }

  exportCases(workspaceSlug: string, projectId: string, moduleId: string, runId?: string): Promise<Blob> {
    return this.unwrap(
      this.get(this.url(workspaceSlug, projectId, "export/"), {
        params: runId ? { run: runId } : { module: moduleId },
        responseType: "blob",
      })
    );
  }

  // import
  previewImport(workspaceSlug: string, projectId: string, file: File): Promise<TQaImportPreview> {
    const form = new FormData();
    form.append("file", file);
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "import/preview/"), form));
  }

  runImport(workspaceSlug: string, projectId: string, file: File, options: TQaImportOptions): Promise<TQaImportResult> {
    const form = new FormData();
    form.append("file", file);
    form.append("options", JSON.stringify(options));
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "import/"), form));
  }

  // help desk (a tracker with is_helpdesk)
  inbox(workspaceSlug: string, projectId: string, queue: TQaHelpdeskQueue): Promise<TQaInbox> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, `helpdesk/inbox/?queue=${queue}`)));
  }

  ticketThread(workspaceSlug: string, projectId: string, bugId: string): Promise<TQaTicketThread> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, `helpdesk/tickets/${bugId}/`)));
  }

  sendTicketMessage(
    workspaceSlug: string,
    projectId: string,
    bugId: string,
    data: { kind: "reply" | "note"; body: string; macro_id?: string }
  ): Promise<TQaTicketThread> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, `helpdesk/tickets/${bugId}/`), data));
  }

  listMacros(workspaceSlug: string, projectId: string): Promise<TQaMacro[]> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, "helpdesk/macros/")));
  }

  createMacro(workspaceSlug: string, projectId: string, data: Partial<TQaMacro>): Promise<TQaMacro> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "helpdesk/macros/"), data));
  }

  updateMacro(workspaceSlug: string, projectId: string, id: string, data: Partial<TQaMacro>): Promise<TQaMacro> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, `helpdesk/macros/${id}/`), data));
  }

  deleteMacro(workspaceSlug: string, projectId: string, id: string): Promise<void> {
    return this.unwrap(this.delete(this.url(workspaceSlug, projectId, `helpdesk/macros/${id}/`)));
  }

  listFaq(workspaceSlug: string, projectId: string): Promise<TQaFaq[]> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, "helpdesk/faq/")));
  }

  createFaq(workspaceSlug: string, projectId: string, data: Partial<TQaFaq>): Promise<TQaFaq> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "helpdesk/faq/"), data));
  }

  updateFaq(workspaceSlug: string, projectId: string, id: string, data: Partial<TQaFaq>): Promise<TQaFaq> {
    return this.unwrap(this.patch(this.url(workspaceSlug, projectId, `helpdesk/faq/${id}/`), data));
  }

  deleteFaq(workspaceSlug: string, projectId: string, id: string): Promise<void> {
    return this.unwrap(this.delete(this.url(workspaceSlug, projectId, `helpdesk/faq/${id}/`)));
  }

  orderFaq(workspaceSlug: string, projectId: string, ids: string[]): Promise<TQaFaq[]> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "helpdesk/faq/order/"), { ids }));
  }

  renameFaqTopic(workspaceSlug: string, projectId: string, from: string, to: string): Promise<TQaFaq[]> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "helpdesk/faq/topics/"), { from, to }));
  }

  faqUsed(workspaceSlug: string, projectId: string, id: string): Promise<void> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, `helpdesk/faq/${id}/used/`), {}));
  }
}

export const qaService = new QaService();
