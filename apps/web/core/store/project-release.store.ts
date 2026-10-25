import { set, sortBy } from "lodash-es";
import { action, makeObservable, observable, runInAction } from "mobx";
import { computedFn } from "mobx-utils";
// plane imports
import type { IProjectRelease, IProjectReleaseIssue, TProjectReleaseFormData } from "@plane/types";
// services
import { ProjectReleaseService } from "@/services/project-release.service";
// store
import type { CoreRootStore } from "./root.store";

export interface IProjectReleaseStore {
  // observables
  isCreateModalOpen: boolean;
  releaseMap: Record<string, IProjectRelease>;
  fetchedProjectMap: Record<string, boolean>;
  /** releaseId -> work items in its scope */
  scopeMap: Record<string, IProjectReleaseIssue[]>;
  /** projectId -> issueId -> releaseIds */
  issueReleaseMap: Record<string, Record<string, string[]>>;
  // ui actions
  toggleCreateModal: (value?: boolean) => void;
  // computed actions
  getProjectReleaseIds: (projectId: string) => string[] | undefined;
  getReleaseById: (releaseId: string) => IProjectRelease | undefined;
  getIssueReleaseIds: (projectId: string, issueId: string) => string[];
  // releases
  fetchReleases: (workspaceSlug: string, projectId: string) => Promise<IProjectRelease[]>;
  fetchRelease: (workspaceSlug: string, projectId: string, releaseId: string) => Promise<IProjectRelease>;
  createRelease: (workspaceSlug: string, projectId: string, data: TProjectReleaseFormData) => Promise<IProjectRelease>;
  updateRelease: (
    workspaceSlug: string,
    projectId: string,
    releaseId: string,
    data: Partial<TProjectReleaseFormData>
  ) => Promise<IProjectRelease>;
  deleteRelease: (workspaceSlug: string, projectId: string, releaseId: string) => Promise<void>;
  // scope
  fetchScope: (workspaceSlug: string, projectId: string, releaseId: string) => Promise<IProjectReleaseIssue[]>;
  addScopeIssues: (workspaceSlug: string, projectId: string, releaseId: string, issueIds: string[]) => Promise<void>;
  removeScopeIssue: (workspaceSlug: string, projectId: string, releaseId: string, issueId: string) => Promise<void>;
  // changelog
  updateChangelog: (
    workspaceSlug: string,
    projectId: string,
    releaseId: string,
    changelogHtml: string
  ) => Promise<void>;
  // work item side
  fetchIssueReleaseMap: (workspaceSlug: string, projectId: string) => Promise<void>;
  setIssueReleases: (workspaceSlug: string, projectId: string, issueId: string, releaseIds: string[]) => Promise<void>;
}

export class ProjectReleaseStore implements IProjectReleaseStore {
  // observables
  isCreateModalOpen = false;
  releaseMap: Record<string, IProjectRelease> = {};
  fetchedProjectMap: Record<string, boolean> = {};
  scopeMap: Record<string, IProjectReleaseIssue[]> = {};
  issueReleaseMap: Record<string, Record<string, string[]>> = {};
  // root store
  rootStore: CoreRootStore;
  // services
  releaseService: ProjectReleaseService;

  constructor(_rootStore: CoreRootStore) {
    makeObservable(this, {
      isCreateModalOpen: observable.ref,
      releaseMap: observable,
      fetchedProjectMap: observable,
      scopeMap: observable,
      issueReleaseMap: observable,
      toggleCreateModal: action,
      fetchReleases: action,
      fetchRelease: action,
      createRelease: action,
      updateRelease: action,
      deleteRelease: action,
      fetchScope: action,
      addScopeIssues: action,
      removeScopeIssue: action,
      updateChangelog: action,
      fetchIssueReleaseMap: action,
      setIssueReleases: action,
    });
    this.rootStore = _rootStore;
    this.releaseService = new ProjectReleaseService();
  }

  toggleCreateModal = (value?: boolean) => {
    this.isCreateModalOpen = value ?? !this.isCreateModalOpen;
  };

  // computed actions
  getProjectReleaseIds = computedFn((projectId: string) => {
    if (!this.fetchedProjectMap[projectId]) return undefined;
    const releases = Object.values(this.releaseMap).filter((release) => release.project_id === projectId);
    return sortBy(releases, [
      (release) => release.sort_order,
      (release) => -new Date(release.created_at).getTime(),
    ]).map((release) => release.id);
  });

  getReleaseById = computedFn((releaseId: string) => this.releaseMap[releaseId]);

  getIssueReleaseIds = computedFn(
    (projectId: string, issueId: string) => this.issueReleaseMap[projectId]?.[issueId] ?? []
  );

  /** merge a release response without dropping the changelog that only the detail response carries */
  private upsertRelease = (release: IProjectRelease) => {
    const existing = this.releaseMap[release.id];
    set(this.releaseMap, [release.id], {
      ...release,
      changelog_html: release.changelog_html ?? existing?.changelog_html,
    });
  };

  // releases
  fetchReleases = async (workspaceSlug: string, projectId: string) => {
    const releases = await this.releaseService.list(workspaceSlug, projectId);
    runInAction(() => {
      // drop releases of this project that no longer exist (deleted elsewhere)
      Object.values(this.releaseMap)
        .filter((release) => release.project_id === projectId)
        .forEach((release) => delete this.releaseMap[release.id]);
      releases.forEach((release) => this.upsertRelease(release));
      set(this.fetchedProjectMap, [projectId], true);
    });
    return releases;
  };

  fetchRelease = async (workspaceSlug: string, projectId: string, releaseId: string) => {
    const release = await this.releaseService.retrieve(workspaceSlug, projectId, releaseId);
    runInAction(() => this.upsertRelease(release));
    return release;
  };

  createRelease = async (workspaceSlug: string, projectId: string, data: TProjectReleaseFormData) => {
    const release = await this.releaseService.create(workspaceSlug, projectId, data);
    runInAction(() => this.upsertRelease(release));
    return release;
  };

  updateRelease = async (
    workspaceSlug: string,
    projectId: string,
    releaseId: string,
    data: Partial<TProjectReleaseFormData>
  ) => {
    const release = await this.releaseService.update(workspaceSlug, projectId, releaseId, data);
    runInAction(() => this.upsertRelease(release));
    return release;
  };

  deleteRelease = async (workspaceSlug: string, projectId: string, releaseId: string) => {
    await this.releaseService.destroy(workspaceSlug, projectId, releaseId);
    runInAction(() => {
      delete this.releaseMap[releaseId];
      delete this.scopeMap[releaseId];
      const projectIssueMap = this.issueReleaseMap[projectId];
      if (projectIssueMap)
        Object.keys(projectIssueMap).forEach((issueId) => {
          projectIssueMap[issueId] = projectIssueMap[issueId].filter((id) => id !== releaseId);
        });
    });
  };

  // scope
  fetchScope = async (workspaceSlug: string, projectId: string, releaseId: string) => {
    const issues = await this.releaseService.listIssues(workspaceSlug, projectId, releaseId);
    runInAction(() => set(this.scopeMap, [releaseId], issues));
    return issues;
  };

  private linkIssue = (projectId: string, issueId: string, releaseId: string, linked: boolean) => {
    const current = this.issueReleaseMap[projectId]?.[issueId] ?? [];
    const next = linked ? Array.from(new Set([...current, releaseId])) : current.filter((id) => id !== releaseId);
    set(this.issueReleaseMap, [projectId, issueId], next);
  };

  addScopeIssues = async (workspaceSlug: string, projectId: string, releaseId: string, issueIds: string[]) => {
    const release = await this.releaseService.addIssues(workspaceSlug, projectId, releaseId, issueIds);
    runInAction(() => {
      this.upsertRelease(release);
      issueIds.forEach((issueId) => this.linkIssue(projectId, issueId, releaseId, true));
    });
    await this.fetchScope(workspaceSlug, projectId, releaseId);
  };

  removeScopeIssue = async (workspaceSlug: string, projectId: string, releaseId: string, issueId: string) => {
    const release = await this.releaseService.removeIssue(workspaceSlug, projectId, releaseId, issueId);
    runInAction(() => {
      this.upsertRelease(release);
      this.linkIssue(projectId, issueId, releaseId, false);
      if (this.scopeMap[releaseId])
        this.scopeMap[releaseId] = this.scopeMap[releaseId].filter((issue) => issue.id !== issueId);
    });
  };

  // changelog
  updateChangelog = async (workspaceSlug: string, projectId: string, releaseId: string, changelogHtml: string) => {
    const changelog = await this.releaseService.updateChangelog(workspaceSlug, projectId, releaseId, changelogHtml);
    runInAction(() => {
      const release = this.releaseMap[releaseId];
      if (release) {
        release.changelog_html = changelog.changelog_html;
        release.updated_at = changelog.updated_at;
      }
    });
  };

  // work item side
  fetchIssueReleaseMap = async (workspaceSlug: string, projectId: string) => {
    const issueMap = await this.releaseService.issueMap(workspaceSlug, projectId);
    runInAction(() => set(this.issueReleaseMap, [projectId], issueMap));
  };

  setIssueReleases = async (workspaceSlug: string, projectId: string, issueId: string, releaseIds: string[]) => {
    const previous = this.getIssueReleaseIds(projectId, issueId);
    // optimistic: the property updates immediately and rolls back on failure
    runInAction(() => set(this.issueReleaseMap, [projectId, issueId], releaseIds));
    try {
      const response = await this.releaseService.setIssueReleases(workspaceSlug, projectId, issueId, releaseIds);
      runInAction(() => set(this.issueReleaseMap, [projectId, issueId], response.release_ids));
      // scope and progress of every touched release changed
      const touched = new Set([...previous, ...releaseIds]);
      touched.forEach((releaseId) => {
        delete this.scopeMap[releaseId];
      });
      await Promise.all(
        Array.from(touched)
          .filter((releaseId) => this.releaseMap[releaseId])
          .map((releaseId) => this.fetchRelease(workspaceSlug, projectId, releaseId).catch(() => undefined))
      );
    } catch (error) {
      runInAction(() => set(this.issueReleaseMap, [projectId, issueId], previous));
      throw error;
    }
  };
}
