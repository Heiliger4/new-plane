import { API_BASE_URL } from "@plane/constants";
import type {
  IGlobalTeamsResponse,
  IProjectTeam,
  IProjectTeamActivity,
  IProjectTeamComment,
  IProjectTeamCycle,
  IProjectTeamCycleDetail,
  IProjectTeamPage,
  IProjectTeamView,
  TIssueParams,
  TIssuesResponse,
  TGlobalTeamFormData,
  TProjectTeamFormData,
  TProjectTeamPageShareData,
  TProjectTeamProgress,
  TProjectTeamRelations,
  TProjectTeamUserProperties,
  TPublicProjectTeamPage,
} from "@plane/types";
import { APIService } from "@/services/api.service";

/**
 * Client for the project-scoped teamspace API (`/projects/:projectId/teams/`).
 */
export class ProjectTeamspaceService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private teamsUrl(workspaceSlug: string, projectId: string) {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}/teams/`;
  }

  private teamUrl(workspaceSlug: string, projectId: string, teamspaceId: string) {
    return `${this.teamsUrl(workspaceSlug, projectId)}${teamspaceId}/`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  // global teamspaces (workspace-wide)
  listGlobalTeams(workspaceSlug: string): Promise<IGlobalTeamsResponse> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/global-teams/`));
  }

  createGlobalTeam(workspaceSlug: string, data: TGlobalTeamFormData): Promise<IGlobalTeamsResponse> {
    return this.unwrap(this.post(`/api/workspaces/${workspaceSlug}/global-teams/`, data));
  }

  updateGlobalTeam(workspaceSlug: string, teamId: string, data: TGlobalTeamFormData): Promise<IGlobalTeamsResponse> {
    return this.unwrap(this.patch(`/api/workspaces/${workspaceSlug}/global-teams/${teamId}/`, data));
  }

  deleteGlobalTeam(workspaceSlug: string, teamId: string): Promise<void> {
    return this.unwrap(this.delete(`/api/workspaces/${workspaceSlug}/global-teams/${teamId}/`));
  }

  /** Enable several global teamspaces in a project (turns the project's teamspaces on) */
  enable(workspaceSlug: string, projectId: string, globalTeamIds: string[]): Promise<IProjectTeam[]> {
    return this.unwrap(
      this.post(`${this.teamsUrl(workspaceSlug, projectId)}enable/`, { global_team_ids: globalTeamIds })
    );
  }

  // teamspaces
  list(workspaceSlug: string, projectId: string): Promise<IProjectTeam[]> {
    return this.unwrap(this.get(this.teamsUrl(workspaceSlug, projectId)));
  }

  retrieve(workspaceSlug: string, projectId: string, teamspaceId: string): Promise<IProjectTeam> {
    return this.unwrap(this.get(this.teamUrl(workspaceSlug, projectId, teamspaceId)));
  }

  create(workspaceSlug: string, projectId: string, data: TProjectTeamFormData): Promise<IProjectTeam> {
    return this.unwrap(this.post(this.teamsUrl(workspaceSlug, projectId), data));
  }

  update(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<TProjectTeamFormData>
  ): Promise<IProjectTeam> {
    return this.unwrap(this.patch(this.teamUrl(workspaceSlug, projectId, teamspaceId), data));
  }

  destroy(workspaceSlug: string, projectId: string, teamspaceId: string): Promise<void> {
    return this.unwrap(this.delete(this.teamUrl(workspaceSlug, projectId, teamspaceId)));
  }

  // work items & overview
  getWorkItems(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    queries?: Partial<Record<TIssueParams, string | boolean>>,
    config = {}
  ): Promise<TIssuesResponse> {
    return this.unwrap(
      this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}work-items/`, { params: queries }, config)
    );
  }

  getProgress(workspaceSlug: string, projectId: string, teamspaceId: string): Promise<TProjectTeamProgress> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}progress/`));
  }

  getRelations(workspaceSlug: string, projectId: string, teamspaceId: string): Promise<TProjectTeamRelations> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}relations/`));
  }

  getUserProperties(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string
  ): Promise<TProjectTeamUserProperties> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}user-properties/`));
  }

  updateUserProperties(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<TProjectTeamUserProperties>
  ): Promise<TProjectTeamUserProperties> {
    return this.unwrap(this.patch(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}user-properties/`, data));
  }

  // cycles
  getCycles(workspaceSlug: string, projectId: string, teamspaceId: string): Promise<IProjectTeamCycle[]> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}cycles/`));
  }

  getCycle(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    cycleId: string
  ): Promise<IProjectTeamCycleDetail> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}cycles/${cycleId}/`));
  }

  // info panel
  getComments(workspaceSlug: string, projectId: string, teamspaceId: string): Promise<IProjectTeamComment[]> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}comments/`));
  }

  createComment(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    commentHtml: string
  ): Promise<IProjectTeamComment> {
    return this.unwrap(
      this.post(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}comments/`, { comment_html: commentHtml })
    );
  }

  deleteComment(workspaceSlug: string, projectId: string, teamspaceId: string, commentId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}comments/${commentId}/`));
  }

  getActivities(workspaceSlug: string, projectId: string, teamspaceId: string): Promise<IProjectTeamActivity[]> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}activities/`));
  }

  // views
  getViews(workspaceSlug: string, projectId: string, teamspaceId: string): Promise<IProjectTeamView[]> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}views/`));
  }

  getView(workspaceSlug: string, projectId: string, teamspaceId: string, viewId: string): Promise<IProjectTeamView> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}views/${viewId}/`));
  }

  createView(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<IProjectTeamView>
  ): Promise<IProjectTeamView> {
    return this.unwrap(this.post(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}views/`, data));
  }

  updateView(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    viewId: string,
    data: Partial<IProjectTeamView>
  ): Promise<IProjectTeamView> {
    return this.unwrap(this.patch(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}views/${viewId}/`, data));
  }

  deleteView(workspaceSlug: string, projectId: string, teamspaceId: string, viewId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}views/${viewId}/`));
  }

  // pages
  getPages(workspaceSlug: string, projectId: string, teamspaceId: string): Promise<IProjectTeamPage[]> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}pages/`));
  }

  getPage(workspaceSlug: string, projectId: string, teamspaceId: string, pageId: string): Promise<IProjectTeamPage> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}pages/${pageId}/`));
  }

  createPage(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<IProjectTeamPage>
  ): Promise<IProjectTeamPage> {
    return this.unwrap(this.post(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}pages/`, data));
  }

  updatePage(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    pageId: string,
    data: Partial<Pick<IProjectTeamPage, "name" | "description_html" | "logo_props">>
  ): Promise<IProjectTeamPage> {
    return this.unwrap(this.patch(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}pages/${pageId}/`, data));
  }

  deletePage(workspaceSlug: string, projectId: string, teamspaceId: string, pageId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}pages/${pageId}/`));
  }

  getPageShare(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    pageId: string
  ): Promise<IProjectTeamPage> {
    return this.unwrap(this.get(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}pages/${pageId}/share/`));
  }

  updatePageShare(
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    pageId: string,
    data: TProjectTeamPageShareData
  ): Promise<IProjectTeamPage> {
    return this.unwrap(
      this.patch(`${this.teamUrl(workspaceSlug, projectId, teamspaceId)}pages/${pageId}/share/`, data)
    );
  }

  getProjectSharedPages(workspaceSlug: string, projectId: string): Promise<IProjectTeamPage[]> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/team-pages/`));
  }

  getPublicPage(token: string): Promise<TPublicProjectTeamPage> {
    return this.unwrap(this.get(`/api/public/team-pages/${token}/`));
  }
}
