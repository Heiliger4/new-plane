import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TTelegramStatus = "not_connected" | "connected" | "disconnected" | "disconnected_by_admin";

/** What is shown about a Telegram connection (never ids or tokens) */
export type TTelegramConnection = {
  status: TTelegramStatus;
  telegram_username: string;
  connected_at: string | null;
  disconnected_at: string | null;
  disconnect_reason?: string;
};

export type TMyTelegram = TTelegramConnection & {
  /** the instance has a Telegram bot set up */
  configured: boolean;
  bot_username: string;
};

export type TTelegramLink = { link: string; expires_at: string };

export type TWorkspaceTelegram = {
  configured: boolean;
  /** by user id; members without an entry aren't connected */
  members: Record<string, TTelegramConnection>;
};

export class TelegramService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private unwrap<T>(request: Promise<{ data: T }>): Promise<T> {
    return request
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** The signed-in person's own connection */
  mine(): Promise<TMyTelegram> {
    return this.unwrap(this.get("/api/users/me/telegram/"));
  }

  /** A single-use link (10 minutes) that opens the bot; pressing Start there connects */
  createLink(): Promise<TTelegramLink> {
    return this.unwrap(this.post("/api/users/me/telegram/"));
  }

  disconnectMine(): Promise<TTelegramConnection> {
    return this.unwrap(this.delete("/api/users/me/telegram/"));
  }

  /** Members' connections (workspace admins) */
  members(workspaceSlug: string): Promise<TWorkspaceTelegram> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/members/telegram/`));
  }

  /** An admin disconnects a member's Telegram (recorded in the audit log) */
  disconnectMember(workspaceSlug: string, workspaceMemberId: string): Promise<TTelegramConnection> {
    return this.unwrap(this.post(`/api/workspaces/${workspaceSlug}/members/${workspaceMemberId}/telegram/disconnect/`));
  }
}

export const telegramService = new TelegramService();

export const TELEGRAM_STATUS_LABELS: Record<TTelegramStatus, string> = {
  not_connected: "Not connected",
  connected: "Connected",
  disconnected: "Not connected",
  disconnected_by_admin: "Disconnected by admin",
};
