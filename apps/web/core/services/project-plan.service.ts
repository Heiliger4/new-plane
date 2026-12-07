import { API_BASE_URL } from "@plane/constants";
import type {
  TPlanDeliverableDetail,
  TPlanDeliverableFormData,
  TPlanHealth,
  TPlanPhase,
  TPlanPortfolioProject,
  TPlanStatusUpdate,
  TPlanStatusUpdateListItem,
  TProjectPlan,
} from "@plane/types";
import { APIService } from "@/services/api.service";

/** Client for a project's plan (`/projects/:projectId/plan/`) and the workspace portfolio. */
export class ProjectPlanService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private base(workspaceSlug: string, projectId: string) {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}/plan`;
  }

  private deliverableUrl(workspaceSlug: string, projectId: string, deliverableId: string) {
    return `${this.base(workspaceSlug, projectId)}/deliverables/${deliverableId}`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  // plan
  getPlan(workspaceSlug: string, projectId: string): Promise<TProjectPlan> {
    return this.unwrap(this.get(`${this.base(workspaceSlug, projectId)}/`));
  }

  setManager(workspaceSlug: string, projectId: string, managerId: string | null): Promise<TProjectPlan> {
    return this.unwrap(this.patch(`${this.base(workspaceSlug, projectId)}/`, { manager_id: managerId }));
  }

  setBaseline(workspaceSlug: string, projectId: string): Promise<TProjectPlan> {
    return this.unwrap(this.post(`${this.base(workspaceSlug, projectId)}/baseline/`, {}));
  }

  // phases
  createPhase(workspaceSlug: string, projectId: string, name: string): Promise<TPlanPhase> {
    return this.unwrap(this.post(`${this.base(workspaceSlug, projectId)}/phases/`, { name }));
  }

  updatePhase(
    workspaceSlug: string,
    projectId: string,
    phaseId: string,
    data: Partial<Pick<TPlanPhase, "name" | "sort_order">>
  ): Promise<TPlanPhase> {
    return this.unwrap(this.patch(`${this.base(workspaceSlug, projectId)}/phases/${phaseId}/`, data));
  }

  deletePhase(workspaceSlug: string, projectId: string, phaseId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.base(workspaceSlug, projectId)}/phases/${phaseId}/`));
  }

  // deliverables
  getDeliverable(workspaceSlug: string, projectId: string, deliverableId: string): Promise<TPlanDeliverableDetail> {
    return this.unwrap(this.get(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/`));
  }

  createDeliverable(
    workspaceSlug: string,
    projectId: string,
    data: Partial<TPlanDeliverableFormData>
  ): Promise<TPlanDeliverableDetail> {
    return this.unwrap(this.post(`${this.base(workspaceSlug, projectId)}/deliverables/`, data));
  }

  updateDeliverable(
    workspaceSlug: string,
    projectId: string,
    deliverableId: string,
    data: Partial<TPlanDeliverableFormData> & { sort_order?: number }
  ): Promise<TPlanDeliverableDetail> {
    return this.unwrap(this.patch(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/`, data));
  }

  deleteDeliverable(workspaceSlug: string, projectId: string, deliverableId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/`));
  }

  // scope
  addScope(
    workspaceSlug: string,
    projectId: string,
    deliverableId: string,
    data: { module_ids?: string[]; issue_ids?: string[]; release_ids?: string[] }
  ): Promise<TPlanDeliverableDetail> {
    return this.unwrap(this.post(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/scope/`, data));
  }

  removeScope(
    workspaceSlug: string,
    projectId: string,
    deliverableId: string,
    scopeId: string
  ): Promise<TPlanDeliverableDetail> {
    return this.unwrap(
      this.delete(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/scope/${scopeId}/`)
    );
  }

  // actions and remarks
  createAction(
    workspaceSlug: string,
    projectId: string,
    deliverableId: string,
    data: { title: string; assignee_id?: string | null; due_date?: string | null }
  ): Promise<{ id: string }> {
    return this.unwrap(this.post(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/actions/`, data));
  }

  updateAction(
    workspaceSlug: string,
    projectId: string,
    deliverableId: string,
    actionId: string,
    data: { title?: string; assignee_id?: string | null; due_date?: string | null; done?: boolean }
  ): Promise<{ id: string; done_at: string | null }> {
    return this.unwrap(
      this.patch(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/actions/${actionId}/`, data)
    );
  }

  deleteAction(workspaceSlug: string, projectId: string, deliverableId: string, actionId: string): Promise<void> {
    return this.unwrap(
      this.delete(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/actions/${actionId}/`)
    );
  }

  createRemark(workspaceSlug: string, projectId: string, deliverableId: string, text: string): Promise<{ id: string }> {
    return this.unwrap(this.post(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/remarks/`, { text }));
  }

  deleteRemark(workspaceSlug: string, projectId: string, deliverableId: string, remarkId: string): Promise<void> {
    return this.unwrap(
      this.delete(`${this.deliverableUrl(workspaceSlug, projectId, deliverableId)}/remarks/${remarkId}/`)
    );
  }

  // weekly status updates
  listUpdates(workspaceSlug: string, projectId: string): Promise<TPlanStatusUpdateListItem[]> {
    return this.unwrap(this.get(`${this.base(workspaceSlug, projectId)}/updates/`));
  }

  currentUpdate(workspaceSlug: string, projectId: string): Promise<TPlanStatusUpdate> {
    return this.unwrap(this.get(`${this.base(workspaceSlug, projectId)}/updates/current/`));
  }

  getUpdate(workspaceSlug: string, projectId: string, updateId: string): Promise<TPlanStatusUpdate> {
    return this.unwrap(this.get(`${this.base(workspaceSlug, projectId)}/updates/${updateId}/`));
  }

  updateDraft(
    workspaceSlug: string,
    projectId: string,
    updateId: string,
    data: { health?: TPlanHealth; risks?: string }
  ): Promise<TPlanStatusUpdate> {
    return this.unwrap(this.patch(`${this.base(workspaceSlug, projectId)}/updates/${updateId}/`, data));
  }

  publishUpdate(
    workspaceSlug: string,
    projectId: string,
    updateId: string,
    data: { health?: TPlanHealth; risks?: string }
  ): Promise<TPlanStatusUpdate> {
    return this.unwrap(this.post(`${this.base(workspaceSlug, projectId)}/updates/${updateId}/publish/`, data));
  }

  // a work item's deliverables
  issueDeliverables(
    workspaceSlug: string,
    projectId: string,
    issueId: string
  ): Promise<{ id: string; name: string }[]> {
    return this.unwrap(
      this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/deliverables/`)
    );
  }

  // workspace
  portfolio(workspaceSlug: string): Promise<TPlanPortfolioProject[]> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/plan-portfolio/`));
  }
}

export const projectPlanService = new ProjectPlanService();
