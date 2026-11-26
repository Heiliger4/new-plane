import { set, sortBy } from "lodash-es";
import { action, makeObservable, observable, runInAction } from "mobx";
import { computedFn } from "mobx-utils";
// plane imports
import type {
  IProjectTeam,
  IProjectTeamCycle,
  IProjectTeamCycleDetail,
  IProjectTeamPage,
  IProjectTeamView,
  TProjectTeamFormData,
  TProjectTeamPageShareData,
} from "@plane/types";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";
// store
import type { CoreRootStore } from "./root.store";

export interface IProjectTeamspaceStore {
  // observables
  isInfoPanelOpen: boolean;
  isCreateModalOpen: boolean;
  searchQuery: string;
  teamspaceMap: Record<string, IProjectTeam>;
  fetchedProjectMap: Record<string, boolean>;
  teamCycleMap: Record<string, IProjectTeamCycle[]>;
  teamCycleDetailMap: Record<string, IProjectTeamCycleDetail>;
  teamPageMap: Record<string, IProjectTeamPage>;
  teamViewMap: Record<string, IProjectTeamView>;
  // ui actions
  toggleInfoPanel: (value?: boolean) => void;
  toggleCreateModal: (value?: boolean) => void;
  setSearchQuery: (query: string) => void;
  // computed actions
  getProjectTeamspaceIds: (projectId: string) => string[] | undefined;
  getTeamspaceById: (teamspaceId: string) => IProjectTeam | undefined;
  getTeamPageIds: (teamspaceId: string) => string[];
  getTeamViewIds: (teamspaceId: string) => string[];
  // teamspace actions
  fetchTeamspaces: (workspaceSlug: string, projectId: string) => Promise<IProjectTeam[]>;
  fetchTeamspace: (workspaceSlug: string, projectId: string, teamspaceId: string) => Promise<IProjectTeam>;
  createTeamspace: (workspaceSlug: string, projectId: string, data: TProjectTeamFormData) => Promise<IProjectTeam>;
  updateTeamspace: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<TProjectTeamFormData>
  ) => Promise<IProjectTeam>;
  deleteTeamspace: (workspaceSlug: string, projectId: string, teamspaceId: string) => Promise<void>;
  // cycles
  fetchTeamCycles: (workspaceSlug: string, projectId: string, teamspaceId: string) => Promise<IProjectTeamCycle[]>;
  fetchTeamCycle: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    cycleId: string
  ) => Promise<IProjectTeamCycleDetail>;
  // pages
  fetchTeamPages: (workspaceSlug: string, projectId: string, teamspaceId: string) => Promise<IProjectTeamPage[]>;
  fetchTeamPage: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    pageId: string
  ) => Promise<IProjectTeamPage>;
  createTeamPage: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<IProjectTeamPage>
  ) => Promise<IProjectTeamPage>;
  updateTeamPage: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    pageId: string,
    data: Partial<Pick<IProjectTeamPage, "name" | "description_html" | "logo_props">>
  ) => Promise<IProjectTeamPage>;
  deleteTeamPage: (workspaceSlug: string, projectId: string, teamspaceId: string, pageId: string) => Promise<void>;
  shareTeamPage: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    pageId: string,
    data: TProjectTeamPageShareData
  ) => Promise<IProjectTeamPage>;
  // views
  fetchTeamViews: (workspaceSlug: string, projectId: string, teamspaceId: string) => Promise<IProjectTeamView[]>;
  fetchTeamView: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    viewId: string
  ) => Promise<IProjectTeamView>;
  createTeamView: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<IProjectTeamView>
  ) => Promise<IProjectTeamView>;
  updateTeamView: (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    viewId: string,
    data: Partial<IProjectTeamView>
  ) => Promise<IProjectTeamView>;
  deleteTeamView: (workspaceSlug: string, projectId: string, teamspaceId: string, viewId: string) => Promise<void>;
}

export class ProjectTeamspaceStore implements IProjectTeamspaceStore {
  // observables
  isInfoPanelOpen = false;
  isCreateModalOpen = false;
  searchQuery = "";
  teamspaceMap: Record<string, IProjectTeam> = {};
  fetchedProjectMap: Record<string, boolean> = {};
  teamCycleMap: Record<string, IProjectTeamCycle[]> = {};
  teamCycleDetailMap: Record<string, IProjectTeamCycleDetail> = {};
  teamPageMap: Record<string, IProjectTeamPage> = {};
  teamViewMap: Record<string, IProjectTeamView> = {};
  // root store
  rootStore: CoreRootStore;
  // services
  teamspaceService: ProjectTeamspaceService;

  constructor(_rootStore: CoreRootStore) {
    makeObservable(this, {
      isInfoPanelOpen: observable.ref,
      toggleInfoPanel: action,
      isCreateModalOpen: observable.ref,
      toggleCreateModal: action,
      searchQuery: observable.ref,
      setSearchQuery: action,
      teamspaceMap: observable,
      fetchedProjectMap: observable,
      teamCycleMap: observable,
      teamCycleDetailMap: observable,
      teamPageMap: observable,
      teamViewMap: observable,
      fetchTeamspaces: action,
      fetchTeamspace: action,
      createTeamspace: action,
      updateTeamspace: action,
      deleteTeamspace: action,
      fetchTeamCycles: action,
      fetchTeamCycle: action,
      fetchTeamPages: action,
      fetchTeamPage: action,
      createTeamPage: action,
      updateTeamPage: action,
      deleteTeamPage: action,
      shareTeamPage: action,
      fetchTeamViews: action,
      fetchTeamView: action,
      createTeamView: action,
      updateTeamView: action,
      deleteTeamView: action,
    });
    this.rootStore = _rootStore;
    this.teamspaceService = new ProjectTeamspaceService();
  }

  toggleInfoPanel = (value?: boolean) => {
    this.isInfoPanelOpen = value ?? !this.isInfoPanelOpen;
  };

  toggleCreateModal = (value?: boolean) => {
    this.isCreateModalOpen = value ?? !this.isCreateModalOpen;
  };

  setSearchQuery = (query: string) => {
    this.searchQuery = query;
  };

  // computed actions
  getProjectTeamspaceIds = computedFn((projectId: string) => {
    if (!this.fetchedProjectMap[projectId]) return undefined;
    const teamspaces = Object.values(this.teamspaceMap).filter((teamspace) => teamspace.project_id === projectId);
    return sortBy(teamspaces, [(teamspace) => teamspace.sort_order, (teamspace) => teamspace.name.toLowerCase()]).map(
      (teamspace) => teamspace.id
    );
  });

  getTeamspaceById = computedFn((teamspaceId: string) => this.teamspaceMap[teamspaceId]);

  getTeamPageIds = computedFn((teamspaceId: string) =>
    sortBy(
      Object.values(this.teamPageMap).filter((page) => page.team === teamspaceId),
      (page) => -new Date(page.updated_at).getTime()
    ).map((page) => page.id)
  );

  getTeamViewIds = computedFn((teamspaceId: string) =>
    sortBy(
      Object.values(this.teamViewMap).filter((view) => view.team === teamspaceId),
      (view) => -new Date(view.created_at).getTime()
    ).map((view) => view.id)
  );

  // teamspaces
  fetchTeamspaces = async (workspaceSlug: string, projectId: string) => {
    const teamspaces = await this.teamspaceService.list(workspaceSlug, projectId);
    runInAction(() => {
      // drop teamspaces of this project that no longer exist (deleted elsewhere)
      Object.values(this.teamspaceMap)
        .filter((teamspace) => teamspace.project_id === projectId)
        .forEach((teamspace) => delete this.teamspaceMap[teamspace.id]);
      teamspaces.forEach((teamspace) => set(this.teamspaceMap, [teamspace.id], teamspace));
      set(this.fetchedProjectMap, [projectId], true);
    });
    return teamspaces;
  };

  fetchTeamspace = async (workspaceSlug: string, projectId: string, teamspaceId: string) => {
    const teamspace = await this.teamspaceService.retrieve(workspaceSlug, projectId, teamspaceId);
    runInAction(() => set(this.teamspaceMap, [teamspace.id], teamspace));
    return teamspace;
  };

  createTeamspace = async (workspaceSlug: string, projectId: string, data: TProjectTeamFormData) => {
    const teamspace = await this.teamspaceService.create(workspaceSlug, projectId, data);
    runInAction(() => set(this.teamspaceMap, [teamspace.id], teamspace));
    return teamspace;
  };

  updateTeamspace = async (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<TProjectTeamFormData>
  ) => {
    const teamspace = await this.teamspaceService.update(workspaceSlug, projectId, teamspaceId, data);
    runInAction(() => set(this.teamspaceMap, [teamspace.id], teamspace));
    // membership drives which work items belong to the teamspace, so cached cycle metrics are stale
    if (data.member_ids || data.lead_ids !== undefined) this.invalidateTeamData(teamspaceId);
    return teamspace;
  };

  deleteTeamspace = async (workspaceSlug: string, projectId: string, teamspaceId: string) => {
    await this.teamspaceService.destroy(workspaceSlug, projectId, teamspaceId);
    runInAction(() => {
      delete this.teamspaceMap[teamspaceId];
      this.invalidateTeamData(teamspaceId);
    });
  };

  private invalidateTeamData = (teamspaceId: string) => {
    runInAction(() => {
      delete this.teamCycleMap[teamspaceId];
      Object.keys(this.teamCycleDetailMap)
        .filter((key) => key.startsWith(`${teamspaceId}:`))
        .forEach((key) => delete this.teamCycleDetailMap[key]);
    });
  };

  // cycles
  fetchTeamCycles = async (workspaceSlug: string, projectId: string, teamspaceId: string) => {
    const cycles = await this.teamspaceService.getCycles(workspaceSlug, projectId, teamspaceId);
    runInAction(() => set(this.teamCycleMap, [teamspaceId], cycles));
    return cycles;
  };

  fetchTeamCycle = async (workspaceSlug: string, projectId: string, teamspaceId: string, cycleId: string) => {
    const cycle = await this.teamspaceService.getCycle(workspaceSlug, projectId, teamspaceId, cycleId);
    runInAction(() => set(this.teamCycleDetailMap, [`${teamspaceId}:${cycleId}`], cycle));
    return cycle;
  };

  // pages
  fetchTeamPages = async (workspaceSlug: string, projectId: string, teamspaceId: string) => {
    const pages = await this.teamspaceService.getPages(workspaceSlug, projectId, teamspaceId);
    runInAction(() => {
      Object.values(this.teamPageMap)
        .filter((page) => page.team === teamspaceId)
        .forEach((page) => delete this.teamPageMap[page.id]);
      pages.forEach((page) => set(this.teamPageMap, [page.id], page));
    });
    return pages;
  };

  fetchTeamPage = async (workspaceSlug: string, projectId: string, teamspaceId: string, pageId: string) => {
    const page = await this.teamspaceService.getPage(workspaceSlug, projectId, teamspaceId, pageId);
    runInAction(() => set(this.teamPageMap, [page.id], { ...this.teamPageMap[page.id], ...page }));
    return page;
  };

  createTeamPage = async (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<IProjectTeamPage>
  ) => {
    const page = await this.teamspaceService.createPage(workspaceSlug, projectId, teamspaceId, data);
    runInAction(() => set(this.teamPageMap, [page.id], page));
    return page;
  };

  updateTeamPage = async (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    pageId: string,
    data: Partial<Pick<IProjectTeamPage, "name" | "description_html" | "logo_props">>
  ) => {
    const page = await this.teamspaceService.updatePage(workspaceSlug, projectId, teamspaceId, pageId, data);
    runInAction(() => set(this.teamPageMap, [page.id], { ...this.teamPageMap[page.id], ...page }));
    return page;
  };

  deleteTeamPage = async (workspaceSlug: string, projectId: string, teamspaceId: string, pageId: string) => {
    await this.teamspaceService.deletePage(workspaceSlug, projectId, teamspaceId, pageId);
    runInAction(() => delete this.teamPageMap[pageId]);
  };

  shareTeamPage = async (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    pageId: string,
    data: TProjectTeamPageShareData
  ) => {
    const page = await this.teamspaceService.updatePageShare(workspaceSlug, projectId, teamspaceId, pageId, data);
    runInAction(() => set(this.teamPageMap, [page.id], { ...this.teamPageMap[page.id], ...page }));
    return page;
  };

  // views
  fetchTeamViews = async (workspaceSlug: string, projectId: string, teamspaceId: string) => {
    const views = await this.teamspaceService.getViews(workspaceSlug, projectId, teamspaceId);
    runInAction(() => {
      Object.values(this.teamViewMap)
        .filter((view) => view.team === teamspaceId)
        .forEach((view) => delete this.teamViewMap[view.id]);
      views.forEach((view) => set(this.teamViewMap, [view.id], view));
    });
    return views;
  };

  fetchTeamView = async (workspaceSlug: string, projectId: string, teamspaceId: string, viewId: string) => {
    const view = await this.teamspaceService.getView(workspaceSlug, projectId, teamspaceId, viewId);
    runInAction(() => set(this.teamViewMap, [view.id], view));
    return view;
  };

  createTeamView = async (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    data: Partial<IProjectTeamView>
  ) => {
    const view = await this.teamspaceService.createView(workspaceSlug, projectId, teamspaceId, data);
    runInAction(() => set(this.teamViewMap, [view.id], view));
    return view;
  };

  updateTeamView = async (
    workspaceSlug: string,
    projectId: string,
    teamspaceId: string,
    viewId: string,
    data: Partial<IProjectTeamView>
  ) => {
    const view = await this.teamspaceService.updateView(workspaceSlug, projectId, teamspaceId, viewId, data);
    runInAction(() => set(this.teamViewMap, [view.id], view));
    return view;
  };

  deleteTeamView = async (workspaceSlug: string, projectId: string, teamspaceId: string, viewId: string) => {
    await this.teamspaceService.deleteView(workspaceSlug, projectId, teamspaceId, viewId);
    runInAction(() => delete this.teamViewMap[viewId]);
  };
}
