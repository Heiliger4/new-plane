import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TActivityAction = "create" | "update" | "delete" | "action";

export type TActivityPerson = { id: string; display_name: string; avatar: string; count: number };

export type TActivityDay = {
  date: string;
  total: number;
  creates: number;
  updates: number;
  deletes: number;
  actions: number;
  people: TActivityPerson[];
  people_count: number;
  top_types: { type: string; count: number }[];
};

export type TActivityChange = {
  field: string;
  label: string;
  kind: "text" | "changed" | "people" | "states" | "labels" | "list" | "boolean" | "object";
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  value: any;
  /** the value it had before, when the log recorded it (in the same form as value) */
  has_before?: boolean;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  before?: any;
  /** the field was sent with the value it already had */
  unchanged?: boolean;
};

export type TActivityEntry = {
  id: number;
  created_at: string;
  time: string;
  seconds: string;
  action: TActivityAction;
  verb: string;
  resource_type: string;
  resource_id: string;
  resource_name: string;
  parent_type: string;
  parent_id: string;
  parent_name: string;
  project_id: string | null;
  project_name: string;
  changes: TActivityChange[];
  method: string;
  path: string;
  via_api_token: boolean;
  ip_address: string;
  user_agent: string;
  actor: {
    id: string;
    display_name: string;
    first_name: string;
    last_name: string;
    avatar: string;
    email: string;
  } | null;
};

export type TActivityMember = {
  id: string;
  display_name: string;
  first_name: string;
  last_name: string;
  avatar: string;
  role: string;
  last_login: string | null;
  last_login_medium: string;
  last_login_ip: string;
  last_login_device: string;
  last_active: string | null;
  last_logout: string | null;
  /** when the account was created (not a sign-in or activity date) */
  account_created: string | null;
};

/** One calendar month of the kept window, newest first; months with no activity have total 0 */
export type TActivityMonth = { month: string; total: number; active_days: number };

export type TActivityFilters = { q?: string; action?: TActivityAction | ""; type?: string; actor?: string };

/** The days an export covers, YYYY-MM-DD in the viewer's time zone */
export type TActivityExportRange = { from?: string; to?: string };
export type TActivityExportRows = { columns: string[]; rows: string[][]; timezone: string };

/** The workspace activity log (last 30 days). */
export class ActivityLogService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  days(
    workspaceSlug: string,
    filters: TActivityFilters
  ): Promise<{
    retention_months: number;
    since: string;
    timezone: string;
    months: TActivityMonth[];
    days: TActivityDay[];
    members: TActivityMember[];
  }> {
    return this.get(`/api/workspaces/${workspaceSlug}/activity-log/`, { params: clean(filters) })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  day(
    workspaceSlug: string,
    date: string,
    filters: TActivityFilters,
    offset = 0
  ): Promise<{ date: string; total: number; next_offset: number | null; entries: TActivityEntry[] }> {
    return this.get(`/api/workspaces/${workspaceSlug}/activity-log/`, { params: { ...clean(filters), date, offset } })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** A CSV or Excel file of the log, with the current filters applied */
  exportFile(
    workspaceSlug: string,
    file: "csv" | "xlsx",
    filters: TActivityFilters,
    range: TActivityExportRange
  ): Promise<Blob> {
    return this.get(`/api/workspaces/${workspaceSlug}/activity-log/export/`, {
      params: { ...clean(filters), ...clean(range), file },
      responseType: "blob",
    })
      .then((response) => response?.data as Blob)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** The same rows as the files, for building a PDF in the browser */
  exportRows(
    workspaceSlug: string,
    filters: TActivityFilters,
    range: TActivityExportRange
  ): Promise<TActivityExportRows> {
    return this.get(`/api/workspaces/${workspaceSlug}/activity-log/export/`, {
      params: { ...clean(filters), ...clean(range), file: "json" },
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}

const clean = (filters: TActivityFilters | TActivityExportRange) =>
  Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== undefined && value !== ""));

export const activityLogService = new ActivityLogService();
