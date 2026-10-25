import { isEmpty, set } from "lodash-es";
import { action, computed, makeObservable, observable, runInAction } from "mobx";
import { computedFn } from "mobx-utils";
// plane imports
import type { TSupportedFilterTypeForUpdate } from "@plane/constants";
import { EIssueFilterType } from "@plane/constants";
import type {
  IIssueDisplayFilterOptions,
  IIssueDisplayProperties,
  IIssueFilters,
  IssuePaginationOptions,
  TIssueKanbanFilters,
  TIssueParams,
  TSupportedFilterForUpdate,
  TWorkItemFilterExpression,
} from "@plane/types";
import { EIssuesStoreType } from "@plane/types";
import { handleIssueQueryParamsByLayout } from "@plane/utils";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";
// local imports
import type { IBaseIssueFilterStore } from "../helpers/issue-filter-helper.store";
import { IssueFilterHelperStore } from "../helpers/issue-filter-helper.store";
import type { IIssueRootStore } from "../root.store";

/**
 * Filters are stored per "filter key": the teamspace id for the teamspace work items, or
 * `${teamspaceId}:${viewId}` while a saved teamspace view is open.
 * Teamspace filters are persisted per user; view filters start from the saved view and stay local.
 */
export const getTeamspaceFilterKey = (teamspaceId: string, viewId?: string) =>
  viewId ? `${teamspaceId}:${viewId}` : teamspaceId;

export interface IProjectTeamspaceIssuesFilter extends IBaseIssueFilterStore {
  getFilterParams: (
    options: IssuePaginationOptions,
    filterKey: string,
    cursor: string | undefined,
    groupId: string | undefined,
    subGroupId: string | undefined
  ) => Partial<Record<TIssueParams, string | boolean>>;
  getIssueFilters(filterKey: string): IIssueFilters | undefined;
  fetchFilters: (workspaceSlug: string, projectId: string, teamspaceId: string, viewId?: string) => Promise<void>;
  updateFilterExpression: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    filters: TWorkItemFilterExpression
  ) => Promise<void>;
  updateFilters: (
    workspaceSlug: string,
    projectId: string,
    filterType: TSupportedFilterTypeForUpdate,
    filters: TSupportedFilterForUpdate,
    teamspaceId: string
  ) => Promise<void>;
}

export class ProjectTeamspaceIssuesFilter extends IssueFilterHelperStore implements IProjectTeamspaceIssuesFilter {
  // observables
  filters: { [filterKey: string]: IIssueFilters } = {};
  // root store
  rootIssueStore: IIssueRootStore;
  // services
  teamspaceService;

  constructor(_rootStore: IIssueRootStore) {
    super();
    makeObservable(this, {
      filters: observable,
      issueFilters: computed,
      appliedFilters: computed,
      fetchFilters: action,
      updateFilterExpression: action,
      updateFilters: action,
    });
    this.rootIssueStore = _rootStore;
    this.teamspaceService = new ProjectTeamspaceService();
  }

  private get currentFilterKey() {
    const { teamspaceId, viewId } = this.rootIssueStore;
    if (!teamspaceId) return undefined;
    return getTeamspaceFilterKey(teamspaceId, viewId);
  }

  private isViewKey(filterKey: string) {
    return filterKey.includes(":");
  }

  get issueFilters() {
    const filterKey = this.currentFilterKey;
    return filterKey ? this.getIssueFilters(filterKey) : undefined;
  }

  get appliedFilters() {
    const filterKey = this.currentFilterKey;
    return filterKey ? this.getAppliedFilters(filterKey) : undefined;
  }

  getIssueFilters(filterKey: string) {
    const displayFilters = this.filters[filterKey] || undefined;
    if (isEmpty(displayFilters)) return undefined;
    return this.computedIssueFilters(displayFilters);
  }

  getAppliedFilters(filterKey: string) {
    const userFilters = this.getIssueFilters(filterKey);
    if (!userFilters) return undefined;

    const filteredParams = handleIssueQueryParamsByLayout(userFilters?.displayFilters?.layout, "issues");
    if (!filteredParams) return undefined;

    const filteredRouteParams: Partial<Record<TIssueParams, string | boolean>> = this.computedFilteredParams(
      userFilters?.richFilters,
      userFilters?.displayFilters,
      filteredParams
    );
    return filteredRouteParams;
  }

  getFilterParams = computedFn(
    (
      options: IssuePaginationOptions,
      filterKey: string,
      cursor: string | undefined,
      groupId: string | undefined,
      subGroupId: string | undefined
    ) => {
      const filterParams = this.getAppliedFilters(filterKey);
      return this.getPaginationParams(filterParams, options, cursor, groupId, subGroupId);
    }
  );

  fetchFilters = async (workspaceSlug: string, projectId: string, teamspaceId: string, viewId?: string) => {
    const filterKey = getTeamspaceFilterKey(teamspaceId, viewId);
    const source = viewId
      ? await this.teamspaceService.getView(workspaceSlug, projectId, teamspaceId, viewId)
      : await this.teamspaceService.getUserProperties(workspaceSlug, projectId, teamspaceId);

    const richFilters: TWorkItemFilterExpression = source?.rich_filters;
    const displayFilters: IIssueDisplayFilterOptions = this.computedDisplayFilters(source?.display_filters);
    const displayProperties: IIssueDisplayProperties = this.computedDisplayProperties(source?.display_properties);

    const kanbanFilters = { group_by: [], sub_group_by: [] };
    const currentUserId = this.rootIssueStore.currentUserId;
    if (currentUserId) {
      const localFilters = this.handleIssuesLocalFilters.get(
        EIssuesStoreType.TEAM_PROJECT_WORK_ITEMS,
        workspaceSlug,
        filterKey,
        currentUserId
      );
      kanbanFilters.group_by = localFilters?.kanban_filters?.group_by || [];
      kanbanFilters.sub_group_by = localFilters?.kanban_filters?.sub_group_by || [];
    }

    runInAction(() => {
      set(this.filters, [filterKey, "richFilters"], richFilters);
      set(this.filters, [filterKey, "displayFilters"], displayFilters);
      set(this.filters, [filterKey, "displayProperties"], displayProperties);
      set(this.filters, [filterKey, "kanbanFilters"], kanbanFilters);
    });
  };

  private persist = async (
    workspaceSlug: string,
    projectId: string,
    filterKey: string,
    data: Record<string, unknown>
  ) => {
    // saved views are only changed explicitly; their filters stay local while browsing
    if (this.isViewKey(filterKey)) return;
    await this.teamspaceService.updateUserProperties(workspaceSlug, projectId, filterKey, data);
  };

  /**
   * NOTE: fallback for the work item filter store; see ProjectIssuesFilter.updateFilterExpression.
   */
  updateFilterExpression: IProjectTeamspaceIssuesFilter["updateFilterExpression"] = async (
    workspaceSlug,
    projectId,
    teamspaceId,
    filters
  ) => {
    const filterKey = this.currentFilterKey ?? teamspaceId;
    runInAction(() => {
      set(this.filters, [filterKey, "richFilters"], filters);
    });
    void this.rootIssueStore.teamProjectWorkItems.fetchIssuesWithExistingPagination(
      workspaceSlug,
      projectId,
      "mutation"
    );
    await this.persist(workspaceSlug, projectId, filterKey, { rich_filters: filters });
  };

  updateFilters: IProjectTeamspaceIssuesFilter["updateFilters"] = async (
    workspaceSlug,
    projectId,
    type,
    filters,
    teamspaceId
  ) => {
    const filterKey = this.currentFilterKey ?? teamspaceId;
    try {
      if (isEmpty(this.filters) || isEmpty(this.filters[filterKey])) return;

      const _filters = {
        displayFilters: this.filters[filterKey].displayFilters as IIssueDisplayFilterOptions,
        displayProperties: this.filters[filterKey].displayProperties as IIssueDisplayProperties,
        kanbanFilters: this.filters[filterKey].kanbanFilters as TIssueKanbanFilters,
      };

      switch (type) {
        case EIssueFilterType.DISPLAY_FILTERS: {
          const updatedDisplayFilters = filters as IIssueDisplayFilterOptions;
          _filters.displayFilters = { ..._filters.displayFilters, ...updatedDisplayFilters };

          if (_filters.displayFilters.group_by === null) {
            _filters.displayFilters.sub_group_by = null;
            updatedDisplayFilters.sub_group_by = null;
          }
          if (
            _filters.displayFilters.layout === "kanban" &&
            _filters.displayFilters.group_by === _filters.displayFilters.sub_group_by
          ) {
            _filters.displayFilters.sub_group_by = null;
            updatedDisplayFilters.sub_group_by = null;
          }
          if (_filters.displayFilters.layout === "kanban" && _filters.displayFilters.group_by === null) {
            _filters.displayFilters.group_by = "state";
            updatedDisplayFilters.group_by = "state";
          }

          runInAction(() => {
            Object.keys(updatedDisplayFilters).forEach((_key) => {
              set(
                this.filters,
                [filterKey, "displayFilters", _key],
                updatedDisplayFilters[_key as keyof IIssueDisplayFilterOptions]
              );
            });
          });

          if (this.getShouldClearIssues(updatedDisplayFilters)) {
            this.rootIssueStore.teamProjectWorkItems.clear(true);
          }
          if (this.getShouldReFetchIssues(updatedDisplayFilters)) {
            void this.rootIssueStore.teamProjectWorkItems.fetchIssuesWithExistingPagination(
              workspaceSlug,
              projectId,
              "mutation"
            );
          }

          await this.persist(workspaceSlug, projectId, filterKey, { display_filters: _filters.displayFilters });
          break;
        }
        case EIssueFilterType.DISPLAY_PROPERTIES: {
          const updatedDisplayProperties = filters as IIssueDisplayProperties;
          _filters.displayProperties = { ..._filters.displayProperties, ...updatedDisplayProperties };

          runInAction(() => {
            Object.keys(updatedDisplayProperties).forEach((_key) => {
              set(
                this.filters,
                [filterKey, "displayProperties", _key],
                updatedDisplayProperties[_key as keyof IIssueDisplayProperties]
              );
            });
          });

          await this.persist(workspaceSlug, projectId, filterKey, {
            display_properties: _filters.displayProperties,
          });
          break;
        }
        case EIssueFilterType.KANBAN_FILTERS: {
          const updatedKanbanFilters = filters as TIssueKanbanFilters;
          _filters.kanbanFilters = { ..._filters.kanbanFilters, ...updatedKanbanFilters };

          const currentUserId = this.rootIssueStore.currentUserId;
          if (currentUserId)
            this.handleIssuesLocalFilters.set(
              EIssuesStoreType.TEAM_PROJECT_WORK_ITEMS,
              type,
              workspaceSlug,
              filterKey,
              currentUserId,
              { kanban_filters: _filters.kanbanFilters }
            );

          runInAction(() => {
            Object.keys(updatedKanbanFilters).forEach((_key) => {
              set(
                this.filters,
                [filterKey, "kanbanFilters", _key],
                updatedKanbanFilters[_key as keyof TIssueKanbanFilters]
              );
            });
          });
          break;
        }
        default:
          break;
      }
    } catch (error) {
      const [keyTeamspaceId, keyViewId] = filterKey.split(":");
      void this.fetchFilters(workspaceSlug, projectId, keyTeamspaceId, keyViewId);
      throw error;
    }
  };
}
