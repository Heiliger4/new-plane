import { API_BASE_URL } from "@plane/constants";
import type {
  IProjectRelease,
  IProjectReleaseIssue,
  TProjectReleaseChangelog,
  TProjectReleaseFormData,
  TProjectReleaseIssueMap,
} from "@plane/types";
import { APIService } from "@/services/api.service";

/**
 * Client for the project releases API (`/projects/:projectId/releases/`).
 */
export class ProjectReleaseService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private projectUrl(workspaceSlug: string, projectId: string) {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}`;
  }

  private releaseUrl(workspaceSlug: string, projectId: string, releaseId: string) {
    return `${this.projectUrl(workspaceSlug, projectId)}/releases/${releaseId}/`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  list(workspaceSlug: string, projectId: string): Promise<IProjectRelease[]> {
    return this.unwrap(this.get(`${this.projectUrl(workspaceSlug, projectId)}/releases/`));
  }

  retrieve(workspaceSlug: string, projectId: string, releaseId: string): Promise<IProjectRelease> {
    return this.unwrap(this.get(this.releaseUrl(workspaceSlug, projectId, releaseId)));
  }

  create(workspaceSlug: string, projectId: string, data: TProjectReleaseFormData): Promise<IProjectRelease> {
    return this.unwrap(this.post(`${this.projectUrl(workspaceSlug, projectId)}/releases/`, data));
  }

  update(
    workspaceSlug: string,
    projectId: string,
    releaseId: string,
    data: Partial<TProjectReleaseFormData>
  ): Promise<IProjectRelease> {
    return this.unwrap(this.patch(this.releaseUrl(workspaceSlug, projectId, releaseId), data));
  }

  destroy(workspaceSlug: string, projectId: string, releaseId: string): Promise<void> {
    return this.unwrap(this.delete(this.releaseUrl(workspaceSlug, projectId, releaseId)));
  }

  // scope
  listIssues(workspaceSlug: string, projectId: string, releaseId: string): Promise<IProjectReleaseIssue[]> {
    return this.unwrap(this.get(`${this.releaseUrl(workspaceSlug, projectId, releaseId)}issues/`));
  }

  addIssues(workspaceSlug: string, projectId: string, releaseId: string, issueIds: string[]): Promise<IProjectRelease> {
    return this.unwrap(
      this.post(`${this.releaseUrl(workspaceSlug, projectId, releaseId)}issues/`, { issue_ids: issueIds })
    );
  }

  removeIssue(workspaceSlug: string, projectId: string, releaseId: string, issueId: string): Promise<IProjectRelease> {
    return this.unwrap(this.delete(`${this.releaseUrl(workspaceSlug, projectId, releaseId)}issues/${issueId}/`));
  }

  // changelog
  updateChangelog(
    workspaceSlug: string,
    projectId: string,
    releaseId: string,
    changelogHtml: string
  ): Promise<TProjectReleaseChangelog> {
    return this.unwrap(
      this.patch(`${this.releaseUrl(workspaceSlug, projectId, releaseId)}changelog/`, {
        changelog_html: changelogHtml,
      })
    );
  }

  // work item side
  issueMap(workspaceSlug: string, projectId: string): Promise<TProjectReleaseIssueMap> {
    return this.unwrap(this.get(`${this.projectUrl(workspaceSlug, projectId)}/release-issues/`));
  }

  setIssueReleases(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    releaseIds: string[]
  ): Promise<{ release_ids: string[] }> {
    return this.unwrap(
      this.post(`${this.projectUrl(workspaceSlug, projectId)}/issues/${issueId}/releases/`, {
        release_ids: releaseIds,
      })
    );
  }
}
