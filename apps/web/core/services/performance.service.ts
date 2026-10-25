import { API_BASE_URL } from "@plane/constants";
import { generateFileUploadPayload, getFileMetaDataForUpload } from "@plane/services";
import type {
  IAwardImage,
  IDeveloperPointLedgerEntry,
  IDeveloperPointRule,
  IKPIDefinition,
  IKPIEvaluation,
  IKPIPerformanceLevel,
  IKPIReward,
  IPerformanceSetting,
  IUnderperformanceFlag,
  TAwardImageCreateResponse,
  TDeveloperPointRuleFormData,
  TEmployeeOfTheMonth,
  TFileSignedURLResponse,
  TIssueTimeTrackingResponse,
  TKPIDefinitionFormData,
  TKPIPerformanceLevelFormData,
  TLeaderboardRow,
  TProjectStateTimers,
  TStateTimerFlag,
  TTimeOverridePayload,
} from "@plane/types";
import { APIService } from "@/services/api.service";
import { FileUploadService } from "@/services/file-upload.service";

/**
 * Client for the time tracking, KPI, point rule and spotlight API.
 */
export class PerformanceService extends APIService {
  private fileUploadService: FileUploadService;

  constructor() {
    super(API_BASE_URL);
    this.fileUploadService = new FileUploadService();
  }

  private projectUrl(workspaceSlug: string, projectId: string) {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}`;
  }

  private performanceUrl(workspaceSlug: string) {
    return `/api/workspaces/${workspaceSlug}/performance`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  // state timer flags
  getStateTimers(workspaceSlug: string, projectId: string): Promise<TProjectStateTimers> {
    return this.unwrap(this.get(`${this.projectUrl(workspaceSlug, projectId)}/state-timers/`));
  }

  updateStateTimer(
    workspaceSlug: string,
    projectId: string,
    stateId: string,
    data: Partial<Pick<TStateTimerFlag, "is_timer_start" | "is_timer_stop">>
  ): Promise<TProjectStateTimers> {
    return this.unwrap(this.patch(`${this.projectUrl(workspaceSlug, projectId)}/state-timers/${stateId}/`, data));
  }

  // work item time tracking
  getIssueTimeTracking(workspaceSlug: string, projectId: string, issueId: string): Promise<TIssueTimeTrackingResponse> {
    return this.unwrap(this.get(`${this.projectUrl(workspaceSlug, projectId)}/issues/${issueId}/time-tracking/`));
  }

  updateIssueTimeTracking(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    data: TTimeOverridePayload
  ): Promise<TIssueTimeTrackingResponse> {
    return this.unwrap(
      this.patch(`${this.projectUrl(workspaceSlug, projectId)}/issues/${issueId}/time-tracking/`, data)
    );
  }

  // settings
  getSettings(workspaceSlug: string): Promise<IPerformanceSetting> {
    return this.unwrap(this.get(`${this.performanceUrl(workspaceSlug)}/settings/`));
  }

  updateSettings(workspaceSlug: string, data: Partial<IPerformanceSetting>): Promise<IPerformanceSetting> {
    return this.unwrap(this.patch(`${this.performanceUrl(workspaceSlug)}/settings/`, data));
  }

  // KPIs, levels and rewards
  listKPIs(workspaceSlug: string): Promise<IKPIDefinition[]> {
    return this.unwrap(this.get(`${this.performanceUrl(workspaceSlug)}/kpis/`));
  }

  createKPI(workspaceSlug: string, data: Partial<TKPIDefinitionFormData>): Promise<IKPIDefinition> {
    return this.unwrap(this.post(`${this.performanceUrl(workspaceSlug)}/kpis/`, data));
  }

  updateKPI(workspaceSlug: string, kpiId: string, data: Partial<TKPIDefinitionFormData>): Promise<IKPIDefinition> {
    return this.unwrap(this.patch(`${this.performanceUrl(workspaceSlug)}/kpis/${kpiId}/`, data));
  }

  deleteKPI(workspaceSlug: string, kpiId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.performanceUrl(workspaceSlug)}/kpis/${kpiId}/`));
  }

  createLevel(
    workspaceSlug: string,
    kpiId: string,
    data: Partial<TKPIPerformanceLevelFormData>
  ): Promise<IKPIPerformanceLevel> {
    return this.unwrap(this.post(`${this.performanceUrl(workspaceSlug)}/kpis/${kpiId}/levels/`, data));
  }

  updateLevel(
    workspaceSlug: string,
    kpiId: string,
    levelId: string,
    data: Partial<TKPIPerformanceLevelFormData>
  ): Promise<IKPIPerformanceLevel> {
    return this.unwrap(this.patch(`${this.performanceUrl(workspaceSlug)}/kpis/${kpiId}/levels/${levelId}/`, data));
  }

  deleteLevel(workspaceSlug: string, kpiId: string, levelId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.performanceUrl(workspaceSlug)}/kpis/${kpiId}/levels/${levelId}/`));
  }

  createReward(workspaceSlug: string, levelId: string, data: Pick<IKPIReward, "reward_type" | "reward_value">) {
    return this.unwrap<IKPIReward>(this.post(`${this.performanceUrl(workspaceSlug)}/levels/${levelId}/rewards/`, data));
  }

  deleteReward(workspaceSlug: string, levelId: string, rewardId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.performanceUrl(workspaceSlug)}/levels/${levelId}/rewards/${rewardId}/`));
  }

  listEvaluations(workspaceSlug: string, params: { developer_id?: string; month?: string } = {}) {
    return this.unwrap<IKPIEvaluation[]>(this.get(`${this.performanceUrl(workspaceSlug)}/evaluations/`, { params }));
  }

  // point rules & ledger
  listPointRules(workspaceSlug: string): Promise<IDeveloperPointRule[]> {
    return this.unwrap(this.get(`${this.performanceUrl(workspaceSlug)}/point-rules/`));
  }

  createPointRule(workspaceSlug: string, data: Partial<TDeveloperPointRuleFormData>): Promise<IDeveloperPointRule> {
    return this.unwrap(this.post(`${this.performanceUrl(workspaceSlug)}/point-rules/`, data));
  }

  updatePointRule(
    workspaceSlug: string,
    ruleId: string,
    data: Partial<TDeveloperPointRuleFormData>
  ): Promise<IDeveloperPointRule> {
    return this.unwrap(this.patch(`${this.performanceUrl(workspaceSlug)}/point-rules/${ruleId}/`, data));
  }

  deletePointRule(workspaceSlug: string, ruleId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.performanceUrl(workspaceSlug)}/point-rules/${ruleId}/`));
  }

  listPointLedger(workspaceSlug: string, params: { developer_id?: string; month?: string } = {}) {
    return this.unwrap<IDeveloperPointLedgerEntry[]>(
      this.get(`${this.performanceUrl(workspaceSlug)}/point-ledger/`, { params })
    );
  }

  // early intervention flags
  listFlags(workspaceSlug: string): Promise<IUnderperformanceFlag[]> {
    return this.unwrap(this.get(`${this.performanceUrl(workspaceSlug)}/flags/`));
  }

  updateFlag(
    workspaceSlug: string,
    flagId: string,
    data: Partial<Pick<IUnderperformanceFlag, "status" | "action_plan_notes" | "improvement_target" | "follow_up_date">>
  ): Promise<IUnderperformanceFlag> {
    return this.unwrap(this.patch(`${this.performanceUrl(workspaceSlug)}/flags/${flagId}/`, data));
  }

  // award pictures
  listAwardImages(workspaceSlug: string): Promise<IAwardImage[]> {
    return this.unwrap(this.get(`${this.performanceUrl(workspaceSlug)}/award-images/`));
  }

  async uploadAwardImage(workspaceSlug: string, title: string, file: File): Promise<IAwardImage> {
    const fileMetaData = await getFileMetaDataForUpload(file);
    const response = await this.unwrap<TAwardImageCreateResponse>(
      this.post(`${this.performanceUrl(workspaceSlug)}/award-images/`, { title, ...fileMetaData })
    );
    if (!response.upload_data) return response.award_image;
    const payload = generateFileUploadPayload(
      { upload_data: response.upload_data } as unknown as TFileSignedURLResponse,
      file
    );
    await this.fileUploadService.uploadFile(response.upload_data.url, payload);
    return this.unwrap(
      this.patch(`${this.performanceUrl(workspaceSlug)}/award-images/${response.award_image.id}/`, {
        is_uploaded: true,
      })
    );
  }

  createAwardImageFromUrl(workspaceSlug: string, title: string, imageUrl: string): Promise<IAwardImage> {
    return this.unwrap<TAwardImageCreateResponse>(
      this.post(`${this.performanceUrl(workspaceSlug)}/award-images/`, { title, image_url: imageUrl })
    ).then((response) => response.award_image);
  }

  updateAwardImage(
    workspaceSlug: string,
    imageId: string,
    data: Partial<Pick<IAwardImage, "title" | "display_order" | "is_active">>
  ): Promise<IAwardImage> {
    return this.unwrap(this.patch(`${this.performanceUrl(workspaceSlug)}/award-images/${imageId}/`, data));
  }

  deleteAwardImage(workspaceSlug: string, imageId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.performanceUrl(workspaceSlug)}/award-images/${imageId}/`));
  }

  // leaderboard & spotlight
  getLeaderboard(workspaceSlug: string, params: { month?: string; limit?: number } = {}) {
    return this.unwrap<{ month: string; results: TLeaderboardRow[] }>(
      this.get(`${this.performanceUrl(workspaceSlug)}/leaderboard/`, { params })
    );
  }

  getEmployeeOfTheMonth(workspaceSlug: string): Promise<TEmployeeOfTheMonth> {
    return this.unwrap(this.get(`${this.performanceUrl(workspaceSlug)}/employee-of-the-month/`));
  }
}
