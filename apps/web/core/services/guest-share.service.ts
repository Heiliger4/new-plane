import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TGuestPerson = { id: string; display_name: string; avatar_url: string | null; organization: string };
export type TWorkItemGuestShares = { shared: TGuestPerson[]; guests: TGuestPerson[] };

/** Which of the project's guests a work item is shared with. */
export class GuestShareService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private url(workspaceSlug: string, projectId: string, issueId: string) {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/guest-shares/`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  list(workspaceSlug: string, projectId: string, issueId: string): Promise<TWorkItemGuestShares> {
    return this.unwrap(this.get(this.url(workspaceSlug, projectId, issueId)));
  }

  share(workspaceSlug: string, projectId: string, issueId: string, guestId: string): Promise<TWorkItemGuestShares> {
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, issueId), { guest_id: guestId }));
  }

  unshare(workspaceSlug: string, projectId: string, issueId: string, guestId: string): Promise<TWorkItemGuestShares> {
    return this.unwrap(this.delete(`${this.url(workspaceSlug, projectId, issueId)}${guestId}/`));
  }
}
