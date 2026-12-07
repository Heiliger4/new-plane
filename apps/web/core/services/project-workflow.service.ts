import { API_BASE_URL } from "@plane/constants";
import type {
  TFeatureWorkflow,
  TWorkflowBoard,
  TWorkflowSendBack,
  TWorkflowSettings,
  TWorkflowStep,
  TWorkflowTeamLabel,
} from "@plane/types";
import { APIService } from "@/services/api.service";

/**
 * Client for the project workflow API: the steps and team labels, a feature's steps, and sending work back.
 */
export class ProjectWorkflowService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private projectUrl(workspaceSlug: string, projectId: string) {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}`;
  }

  private issueUrl(workspaceSlug: string, projectId: string, issueId: string) {
    return `${this.projectUrl(workspaceSlug, projectId)}/issues/${issueId}/workflow/`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  settings(workspaceSlug: string, projectId: string): Promise<TWorkflowSettings> {
    return this.unwrap(this.get(`${this.projectUrl(workspaceSlug, projectId)}/workflow/`));
  }

  saveSettings(
    workspaceSlug: string,
    projectId: string,
    data: { steps: TWorkflowStep[]; labels: TWorkflowTeamLabel[] }
  ): Promise<TWorkflowSettings> {
    return this.unwrap(this.put(`${this.projectUrl(workspaceSlug, projectId)}/workflow/`, data));
  }

  board(workspaceSlug: string, projectId: string): Promise<TWorkflowBoard> {
    return this.unwrap(this.get(`${this.projectUrl(workspaceSlug, projectId)}/workflow/board/`));
  }

  feature(workspaceSlug: string, projectId: string, issueId: string): Promise<TFeatureWorkflow> {
    return this.unwrap(this.get(this.issueUrl(workspaceSlug, projectId, issueId)));
  }

  addSteps(workspaceSlug: string, projectId: string, issueId: string): Promise<TFeatureWorkflow> {
    return this.unwrap(this.post(`${this.issueUrl(workspaceSlug, projectId, issueId)}steps/`, {}));
  }

  sendBack(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    data: TWorkflowSendBack
  ): Promise<TFeatureWorkflow> {
    return this.unwrap(this.post(`${this.issueUrl(workspaceSlug, projectId, issueId)}send-back/`, data));
  }
}
