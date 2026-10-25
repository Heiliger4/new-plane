import { action, makeObservable, runInAction } from "mobx";
// plane imports
import type {
  IssuePaginationOptions,
  TBulkOperationsPayload,
  TIssue,
  TIssuesResponse,
  TLoader,
  ViewFlags,
} from "@plane/types";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";
// local imports
import type { IBaseIssuesStore } from "../helpers/base-issues.store";
import { BaseIssuesStore } from "../helpers/base-issues.store";
import type { IIssueRootStore } from "../root.store";
import type { IProjectTeamspaceIssuesFilter } from "./filter.store";
import { getTeamspaceFilterKey } from "./filter.store";

export interface IProjectTeamspaceIssues extends IBaseIssuesStore {
  viewFlags: ViewFlags;
  fetchIssues: (
    workspaceSlug: string,
    projectId: string,
    loadType: TLoader,
    options: IssuePaginationOptions
  ) => Promise<TIssuesResponse | undefined>;
  fetchIssuesWithExistingPagination: (
    workspaceSlug: string,
    projectId: string,
    loadType: TLoader
  ) => Promise<TIssuesResponse | undefined>;
  fetchNextIssues: (
    workspaceSlug: string,
    projectId: string,
    groupId?: string,
    subGroupId?: string
  ) => Promise<TIssuesResponse | undefined>;
  createIssue: (workspaceSlug: string, projectId: string, data: Partial<TIssue>) => Promise<TIssue>;
  updateIssue: (workspaceSlug: string, projectId: string, issueId: string, data: Partial<TIssue>) => Promise<void>;
  archiveIssue: (workspaceSlug: string, projectId: string, issueId: string) => Promise<void>;
  quickAddIssue: (workspaceSlug: string, projectId: string, data: TIssue) => Promise<TIssue | undefined>;
  removeBulkIssues: (workspaceSlug: string, projectId: string, issueIds: string[]) => Promise<void>;
  archiveBulkIssues: (workspaceSlug: string, projectId: string, issueIds: string[]) => Promise<void>;
  bulkUpdateProperties: (workspaceSlug: string, projectId: string, data: TBulkOperationsPayload) => Promise<void>;
}

/**
 * Work items of a project teamspace: the project work items assigned to at least one teamspace member.
 * The teamspace (and optional saved view) come from the route, like the cycle and module stores.
 */
export class ProjectTeamspaceIssues extends BaseIssuesStore implements IProjectTeamspaceIssues {
  viewFlags = {
    enableQuickAdd: false, // a new work item has no assignee yet, so it would not belong to the teamspace
    enableIssueCreation: true,
    enableInlineEditing: true,
  };
  issueFilterStore: IProjectTeamspaceIssuesFilter;
  teamspaceService: ProjectTeamspaceService;

  constructor(_rootStore: IIssueRootStore, issueFilterStore: IProjectTeamspaceIssuesFilter) {
    super(_rootStore, issueFilterStore);
    makeObservable(this, {
      fetchIssues: action,
      fetchNextIssues: action,
      fetchIssuesWithExistingPagination: action,
    });
    this.issueFilterStore = issueFilterStore;
    this.teamspaceService = new ProjectTeamspaceService();
  }

  private get routeIds() {
    const { teamspaceId, viewId } = this.rootIssueStore;
    return { teamspaceId, filterKey: teamspaceId ? getTeamspaceFilterKey(teamspaceId, viewId) : undefined };
  }

  fetchParentStats = () => {};

  updateParentStats = () => {};

  fetchIssues = async (
    workspaceSlug: string,
    projectId: string,
    loadType: TLoader = "init-loader",
    options: IssuePaginationOptions,
    isExistingPaginationOptions: boolean = false
  ) => {
    const { teamspaceId, filterKey } = this.routeIds;
    if (!teamspaceId || !filterKey) return;
    let signal: AbortSignal | undefined;
    try {
      runInAction(() => {
        this.setLoader(loadType);
        this.clear(!isExistingPaginationOptions);
      });
      const params = this.issueFilterStore?.getFilterParams(options, filterKey, undefined, undefined, undefined);
      signal = this.controller.signal;
      const response = await this.teamspaceService.getWorkItems(workspaceSlug, projectId, teamspaceId, params, {
        signal,
      });
      this.onfetchIssues(response, options, workspaceSlug, projectId, teamspaceId, !isExistingPaginationOptions);
      return response;
    } catch (error) {
      // replaced by a newer request (filters or layout changed): nothing to report
      if (signal?.aborted) return;
      this.setLoader(undefined);
      throw error;
    }
  };

  fetchNextIssues = async (workspaceSlug: string, projectId: string, groupId?: string, subGroupId?: string) => {
    const { teamspaceId, filterKey } = this.routeIds;
    const cursorObject = this.getPaginationData(groupId, subGroupId);
    if (!teamspaceId || !filterKey || !this.paginationOptions || (cursorObject && !cursorObject?.nextPageResults))
      return;
    try {
      this.setLoader("pagination", groupId, subGroupId);
      const params = this.issueFilterStore?.getFilterParams(
        this.paginationOptions,
        filterKey,
        this.getNextCursor(groupId, subGroupId),
        groupId,
        subGroupId
      );
      const response = await this.teamspaceService.getWorkItems(workspaceSlug, projectId, teamspaceId, params);
      this.onfetchNexIssues(response, groupId, subGroupId);
      return response;
    } catch (error) {
      this.setLoader(undefined, groupId, subGroupId);
      throw error;
    }
  };

  fetchIssuesWithExistingPagination = async (
    workspaceSlug: string,
    projectId: string,
    loadType: TLoader = "mutation"
  ) => {
    if (!this.paginationOptions) return;
    return await this.fetchIssues(workspaceSlug, projectId, loadType, this.paginationOptions, true);
  };

  override createIssue = async (workspaceSlug: string, projectId: string, data: Partial<TIssue>) => {
    // whether the new work item belongs to the teamspace depends on its assignees, so let the server decide
    const response = await super.createIssue(workspaceSlug, projectId, data, "", false);
    if (response?.assignee_ids?.length) void this.fetchIssuesWithExistingPagination(workspaceSlug, projectId);
    return response;
  };

  archiveBulkIssues = this.bulkArchiveIssues;
  quickAddIssue = this.issueQuickAdd;
  updateIssue = this.issueUpdate;
  archiveIssue = this.issueArchive;
}
