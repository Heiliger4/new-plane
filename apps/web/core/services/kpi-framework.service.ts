import { API_BASE_URL } from "@plane/constants";
import type {
  IKPIEmployeeOfTheMonthResponse,
  IKPICalculationRun,
  IKPICalculationStatus,
  IKPICatalog,
  IKPIGlobalDirectorRow,
  IKPIDirectorsResponse,
  IKPILeaderboard,
  IKPIRatingPanel,
  IKPIScorecard,
  IKPITemplate,
  IKPITemplateVersion,
  TKPICustomTemplateFormData,
  TKPIRatingSubmission,
  TKPIVersionUpdate,
} from "@plane/types";
import { APIService } from "@/services/api.service";

/**
 * Client for the Engineering KPI framework: templates and versions, calculation, leaderboard,
 * and teamspace ratings.
 */
export class KPIFrameworkService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private kpiUrl(workspaceSlug: string) {
    return `/api/workspaces/${workspaceSlug}/kpi`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  getCatalog(workspaceSlug: string): Promise<IKPICatalog> {
    return this.unwrap(this.get(`${this.kpiUrl(workspaceSlug)}/templates/`));
  }

  createTemplate(workspaceSlug: string, data: TKPICustomTemplateFormData): Promise<IKPITemplate> {
    return this.unwrap(this.post(`${this.kpiUrl(workspaceSlug)}/custom-templates/`, data));
  }

  deleteTemplate(workspaceSlug: string, templateKey: string): Promise<void> {
    return this.unwrap(this.delete(`${this.kpiUrl(workspaceSlug)}/custom-templates/${templateKey}/`));
  }

  updateVersion(
    workspaceSlug: string,
    templateKey: string,
    versionId: string,
    data: TKPIVersionUpdate
  ): Promise<{ version: IKPITemplateVersion; branched: boolean; rebalanced: boolean }> {
    return this.unwrap(
      this.patch(`${this.kpiUrl(workspaceSlug)}/templates/${templateKey}/versions/${versionId}/`, data)
    );
  }

  enforceVersion(workspaceSlug: string, templateKey: string, versionId: string): Promise<IKPITemplateVersion> {
    return this.unwrap(this.post(`${this.kpiUrl(workspaceSlug)}/templates/${templateKey}/versions/${versionId}/`, {}));
  }

  discardVersion(workspaceSlug: string, templateKey: string, versionId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.kpiUrl(workspaceSlug)}/templates/${templateKey}/versions/${versionId}/`));
  }

  getDirectors(workspaceSlug: string): Promise<IKPIDirectorsResponse> {
    return this.unwrap(this.get(`${this.kpiUrl(workspaceSlug)}/directors/`));
  }

  /** `globalTeamId`: directors are set per global teamspace, for every project; the whole list each time */
  setDirectors(workspaceSlug: string, globalTeamId: string, directorIds: string[]): Promise<IKPIGlobalDirectorRow> {
    return this.unwrap(
      this.patch(`${this.kpiUrl(workspaceSlug)}/directors/${globalTeamId}/`, { director_ids: directorIds })
    );
  }

  getCalculationStatus(workspaceSlug: string, month: string): Promise<IKPICalculationStatus> {
    return this.unwrap(this.get(`${this.kpiUrl(workspaceSlug)}/calculation/`, { params: { month } }));
  }

  recalculate(workspaceSlug: string, month: string): Promise<IKPICalculationRun> {
    return this.unwrap(this.post(`${this.kpiUrl(workspaceSlug)}/calculation/`, { month }));
  }

  getLeaderboard(
    workspaceSlug: string,
    params: { month: string; team_id?: string; template?: string; global_team_id?: string }
  ): Promise<IKPILeaderboard> {
    return this.unwrap(this.get(`${this.kpiUrl(workspaceSlug)}/leaderboard/`, { params }));
  }

  /** One winner per global teamspace: for `month`, or last month's (this month's leaders while it has none) */
  getEmployeeOfTheMonth(workspaceSlug: string, month?: string): Promise<IKPIEmployeeOfTheMonthResponse> {
    return this.unwrap(
      this.get(`${this.kpiUrl(workspaceSlug)}/employee-of-the-month/`, { params: month ? { month } : {} })
    );
  }

  getScorecard(workspaceSlug: string, memberId: string, month: string): Promise<IKPIScorecard> {
    return this.unwrap(this.get(`${this.kpiUrl(workspaceSlug)}/members/${memberId}/scorecard/`, { params: { month } }));
  }

  getRatingPanel(workspaceSlug: string, projectId: string, teamId: string): Promise<IKPIRatingPanel> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/teams/${teamId}/kpi/ratings/`));
  }

  submitRatings(
    workspaceSlug: string,
    projectId: string,
    teamId: string,
    ratings: TKPIRatingSubmission[]
  ): Promise<IKPIRatingPanel> {
    return this.unwrap(
      this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/teams/${teamId}/kpi/ratings/`, { ratings })
    );
  }
}

export const kpiFrameworkService = new KPIFrameworkService();
