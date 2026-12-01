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

/** A project's health on the Overview: active projects are off track (3+ overdue), at risk (1-2) or on track. */
export type TPortfolioGroup = "off_track" | "at_risk" | "on_track" | "completed" | "not_started";

export type TPortfolioProject = {
  id: string;
  name: string;
  identifier: string;
  logo_props: Record<string, unknown>;
  group: TPortfolioGroup;
  total: number;
  completed: number;
  in_progress: number;
  open: number;
  overdue: number;
  /** % delivered, or null when it has no work items */
  completion: number | null;
  people: number;
  teamspaces: number;
};

/** The dashboard's Overview figures (GET dashboard/overview/). */
export type TPortfolioOverview = {
  updated_at: string;
  projects: TPortfolioProject[];
  counts: Record<"total" | "active" | TPortfolioGroup, number>;
  work: { total: number; started: number; in_progress: number; completed: number; open: number };
  overdue: { total: number; buckets: { under_week: number; weeks: number; over_month: number } };
  on_hold: {
    total: number;
    counts: { internal_on_hold: number; third_party_on_hold: number; parked: number };
  };
  people: {
    total: number;
    contributing: number;
    developers: number;
    directors: number;
    ctos: number;
    team_leads: number;
  };
  waiting: { approvals: number; invites: number };
  /** each teamspace's people and how many of them lead, biggest first */
  teamspaces?: { id: string; name: string; people: number; leads: number }[];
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

  /** Every figure the Overview's widgets show, in one request. */
  getOverview(workspaceSlug: string): Promise<TPortfolioOverview> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/overview/`));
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
