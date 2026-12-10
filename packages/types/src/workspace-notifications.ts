import type { ENotificationFilterType } from "./enums";
import type { IUserLite } from "./users";

// filters
export type TNotificationFilter = {
  type: {
    [key in ENotificationFilterType]: boolean;
  };
  snoozed: boolean;
  archived: boolean;
  read: boolean;
};

// notification payload
export type TNotificationIssueLite = {
  id: string | undefined;
  sequence_id: number | undefined;
  identifier: string | undefined;
  name: string | undefined;
  state_name: string | undefined;
  state_group: string | undefined;
};

/** A mention outside work items: in a page or a teamspace discussion */
export type TNotificationMention = {
  kind: "page" | "teamspace_comment";
  project_id: string;
  /** the page or the teamspace's name */
  name: string;
  /** the text around the mention */
  excerpt: string;
  page_id?: string;
  teamspace_id?: string;
  comment_id?: string;
};

export type TNotificationDeadlineReportItem = {
  id: string;
  project_id: string;
  identifier: string;
  sequence_id: number;
  key: string;
  name: string;
  /** who answers for it (its assignees, else its creator) */
  owners: string[];
  /** the receiver is one of them */
  mine: boolean;
  /** the team leads of its owners in its project */
  team_leads?: string[];
  /** its due date */
  due?: string | null;
  /** overdue items: days past the due date */
  days_late?: number;
  url: string;
};

export type TNotificationDeadlineReport = {
  date: string;
  /** how many work items missed their deadline (the list may be shorter) */
  count: number;
  items: TNotificationDeadlineReportItem[];
  /** every work item still past its due date (the list may be shorter than overdue_count) */
  overdue?: TNotificationDeadlineReportItem[];
  overdue_count?: number;
  /** the receiver's team members with no open work (for team leads and directors) */
  idle?: { member_id: string; name: string; url: string }[];
  idle_count?: number;
};

export type TNotificationDefect = {
  id: string;
  project_id: string;
  /** like BUG-12 */
  key: string;
  title: string;
  tracker: string;
  /** "defect", or "ticket" in a help desk */
  noun: string;
};

export type TNotificationData = {
  /** work item notifications */
  issue?: TNotificationIssueLite | undefined;
  /** mentions in pages and teamspace discussions */
  mention?: TNotificationMention;
  /** the evening report of the day's missed deadlines (entity_name "deadline_report") */
  deadline_report?: TNotificationDeadlineReport;
  /** a defect or ticket assigned to the receiver (entity_name "qa_bug") */
  defect?: TNotificationDefect;
  issue_activity?: {
    id: string | undefined;
    actor: string | undefined;
    field: string | undefined;
    issue_comment: string | undefined;
    verb: "created" | "updated" | "deleted";
    new_value: string | undefined;
    old_value: string | undefined;
  };
};

export type TNotification = {
  id: string;
  title: string | undefined;
  data: TNotificationData | undefined;
  entity_identifier: string | undefined;
  entity_name: string | undefined;
  message_html: string | undefined;
  message: undefined;
  message_stripped: undefined;
  sender: string | undefined;
  receiver: string | undefined;
  triggered_by: string | undefined;
  triggered_by_details: IUserLite | undefined;
  read_at: string | undefined;
  archived_at: string | undefined;
  snoozed_till: string | undefined;
  is_inbox_issue: boolean | undefined;
  is_mentioned_notification: boolean | undefined;
  workspace: string | undefined;
  project: string | undefined;
  created_at: string | undefined;
  updated_at: string | undefined;
  created_by: string | undefined;
  updated_by: string | undefined;
};

// notification paginated information
export type TNotificationPaginatedInfoQueryParams = {
  type?: string | undefined;
  snoozed?: boolean;
  archived?: boolean;
  mentioned?: boolean;
  read?: boolean;
  per_page?: number;
  cursor?: string;
};

export type TNotificationPaginatedInfo = {
  next_cursor: string | undefined;
  prev_cursor: string | undefined;
  next_page_results: boolean | undefined;
  prev_page_results: boolean | undefined;
  total_pages: number | undefined;
  extra_stats: string | undefined;
  count: number | undefined; // current paginated results count
  total_count: number | undefined; // total available results count
  results: TNotification[] | undefined;
  grouped_by: string | undefined;
  sub_grouped_by: string | undefined;
};

// notification count
export type TUnreadNotificationsCount = {
  total_unread_notifications_count: number;
  mention_unread_notifications_count: number;
};

export type TNotificationLite = {
  workspace_slug: string | undefined;
  project_id: string | undefined;
  notification_id: string | undefined;
  issue_id: string | undefined;
  is_inbox_issue: boolean | undefined;
};
