import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TNotificationCategory = "property_change" | "state_change" | "issue_completed" | "comment" | "mention";
/** the workspace policy also covers missed deadlines and their daily report (not member settings) */
export type TPolicyCategory = TNotificationCategory | "deadline" | "deadline_report" | "defect" | "idle_people";
export type TNotificationChannel = "in_app" | "email" | "telegram";
export type TNotificationFlags = Record<TNotificationCategory, boolean>;

export type TNotificationSettingsMember = {
  id: string;
  display_name: string;
  full_name: string;
  email: string;
  avatar: string;
  role: number;
  preferences: TNotificationFlags;
  /** the evening report of missed deadlines: their usual one, and the teamspaces' reports they also get */
  daily_report: TDailyReportSetting;
};

export type TDailyReportSetting = {
  /** their own work items and their people's (the usual report) */
  own: boolean;
  /** every teamspace's missed work items */
  all_teamspaces: boolean;
  /** these teamspaces' missed work items */
  teamspace_ids: string[];
};

export type TWorkspaceNotificationSettings = {
  categories: TNotificationCategory[];
  policy_categories?: TPolicyCategory[];
  policy: Record<TNotificationChannel, Partial<Record<TPolicyCategory, boolean>>>;
  members: TNotificationSettingsMember[];
  /** the workspace's teamspaces, for the "Daily report" chips */
  teamspaces?: { id: string; name: string }[];
  changed?: number;
};

export type TNotificationSettingsUpdate =
  | { policy: Partial<Record<TNotificationChannel, Partial<Record<TPolicyCategory, boolean>>>> }
  | ({ preferences: Partial<TNotificationFlags> } & ({ member_ids: string[] } | { all: true }))
  | { daily_report: TDailyReportSetting & { member_id: string } };

/** Workspace notification settings (admins only): the workspace policy and members' settings. */
export class WorkspaceNotificationSettingsService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  fetchSettings(workspaceSlug: string): Promise<TWorkspaceNotificationSettings> {
    return this.get(`/api/workspaces/${workspaceSlug}/notification-settings/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  updateSettings(workspaceSlug: string, data: TNotificationSettingsUpdate): Promise<TWorkspaceNotificationSettings> {
    return this.patch(`/api/workspaces/${workspaceSlug}/notification-settings/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}

export const workspaceNotificationSettingsService = new WorkspaceNotificationSettingsService();
