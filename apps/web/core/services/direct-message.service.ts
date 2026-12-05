import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TDirectMessage = {
  id: string;
  sender_id: string;
  receiver_id: string;
  body: string;
  created_at: string;
  read_at: string | null;
};

export type TConversation = {
  user_id: string;
  last_message: { body: string; created_at: string; mine: boolean };
  unread: number;
};

/** The private conversation between the signed-in person and one other member (from a profile page). */
class DirectMessageService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private url(workspaceSlug: string, userId: string, suffix = "") {
    return `/api/workspaces/${workspaceSlug}/direct-messages/${userId}/${suffix}`;
  }

  /** The signed-in person's conversations, most recent first. */
  conversations(workspaceSlug: string): Promise<TConversation[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/direct-messages/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  list(workspaceSlug: string, userId: string): Promise<TDirectMessage[]> {
    return this.get(this.url(workspaceSlug, userId))
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  send(workspaceSlug: string, userId: string, body: string): Promise<TDirectMessage> {
    return this.post(this.url(workspaceSlug, userId), { body })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  remove(workspaceSlug: string, userId: string, messageId: string): Promise<void> {
    return this.delete(this.url(workspaceSlug, userId, `${messageId}/`))
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}

export const directMessageService = new DirectMessageService();
