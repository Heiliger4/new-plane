import { API_BASE_URL } from "@plane/constants";
import type {
  IDashboardBreakdown,
  IDashboardOnHold,
  IDashboardOverdue,
  IDashboardPerson,
  IDashboardPersonItem,
  IDashboardProjectCard,
  IDashboardProjectDetail,
  IDashboardProjectItems,
  IDashboardTeamspace,
  IDashboardTeamspaceDetail,
  IDashboardWorkItem,
  IDashboardWorkload,
  TDashboardItemKind,
  TStateGroups,
} from "@plane/types";
import { APIService } from "@/services/api.service";

/** A work item behind one row of the sprint workload table. */
export type TDashboardMemberSprintItem = IDashboardWorkItem & {
  state_group: TStateGroups | null;
  priority: "urgent" | "high" | "medium" | "low" | "none" | null;
  is_overdue: boolean;
  is_blocked: boolean;
};

/** Executive Dashboard data; every call needs the "View Executive Dashboard" permission. */
export class ExecutiveDashboardService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private url(workspaceSlug: string) {
    return `/api/workspaces/${workspaceSlug}/dashboard`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data ?? error;
      });
  }

  getProjects(
    workspaceSlug: string
  ): Promise<{ projects: IDashboardProjectCard[]; teamspace_count: number; pending_invites?: number }> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/projects/`));
  }

  getProject(workspaceSlug: string, projectId: string): Promise<IDashboardProjectDetail> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/projects/${projectId}/`));
  }

  getProjectItems(workspaceSlug: string, projectId: string, kind: TDashboardItemKind): Promise<IDashboardProjectItems> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/projects/${projectId}/items/`, { params: { kind } }));
  }

  getSprint(workspaceSlug: string, projectId: string, sprintId: string): Promise<IDashboardBreakdown> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/projects/${projectId}/sprints/${sprintId}/`));
  }

  getModule(workspaceSlug: string, projectId: string, moduleId: string): Promise<IDashboardBreakdown> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/projects/${projectId}/modules/${moduleId}/`));
  }

  getTeamspaces(workspaceSlug: string): Promise<{ teamspaces: IDashboardTeamspace[] }> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/teamspaces/`));
  }

  getTeamspace(workspaceSlug: string, teamId: string): Promise<IDashboardTeamspaceDetail> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/teamspaces/${teamId}/`));
  }

  /** the Members, or with "management" everyone above them (admins, the C-Suite, directors) */
  getPeople(workspaceSlug: string, group?: "management"): Promise<{ people: IDashboardPerson[] }> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/people/`, group ? { params: { group } } : {}));
  }

  getPersonItems(workspaceSlug: string, memberId: string): Promise<{ items: IDashboardPersonItem[] }> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/people/${memberId}/items/`));
  }

  getOverdue(workspaceSlug: string): Promise<IDashboardOverdue> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/overdue/`));
  }

  getOnHold(workspaceSlug: string): Promise<IDashboardOnHold> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/on-hold/`));
  }

  getWorkload(workspaceSlug: string, teamId: string, sprintId: string): Promise<IDashboardWorkload> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/teamspaces/${teamId}/sprints/${sprintId}/workload/`));
  }

  getMemberSprintItems(
    workspaceSlug: string,
    teamId: string,
    sprintId: string,
    memberId: string
  ): Promise<{ items: TDashboardMemberSprintItem[] }> {
    return this.unwrap(
      this.get(`${this.url(workspaceSlug)}/teamspaces/${teamId}/sprints/${sprintId}/workload/${memberId}/items/`)
    );
  }
}

export const executiveDashboardService = new ExecutiveDashboardService();
