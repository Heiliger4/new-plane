import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { getNumberCount } from "@plane/utils";
// components
import { CountChip } from "@/components/common/count-chip";
// hooks
import { useWorkspaceNotifications } from "@/hooks/store/notifications";
import { useApprovalsSummary } from "@/components/deadlines/use-approvals";

/** New notifications have no push channel, so the count is checked every 30 seconds and whenever the tab is focused */
export const NOTIFICATION_REFRESH_MS = 30_000;

type TNotificationAppSidebarOption = {
  workspaceSlug: string;
};

export const NotificationAppSidebarOption = observer(function NotificationAppSidebarOption(
  props: TNotificationAppSidebarOption
) {
  const { workspaceSlug } = props;
  // hooks
  const { unreadNotificationsCount, getUnreadNotificationsCount } = useWorkspaceNotifications();
  // delay cases waiting on the person count as notifications too
  const { data: approvals } = useApprovalsSummary(workspaceSlug);
  const approvalsWaiting = (approvals?.waiting_on_me ?? 0) + (approvals?.to_justify ?? 0);

  useSWR(
    workspaceSlug ? "WORKSPACE_UNREAD_NOTIFICATION_COUNT" : null,
    workspaceSlug ? () => getUnreadNotificationsCount(workspaceSlug) : null,
    { refreshInterval: NOTIFICATION_REFRESH_MS, revalidateOnFocus: true }
  );

  // derived values
  const isMentionsEnabled = unreadNotificationsCount.mention_unread_notifications_count > 0;
  const totalNotifications =
    (isMentionsEnabled
      ? unreadNotificationsCount.mention_unread_notifications_count
      : unreadNotificationsCount.total_unread_notifications_count) + approvalsWaiting;

  if (totalNotifications <= 0) return <></>;

  return (
    <div className="ml-auto">
      <CountChip count={`${isMentionsEnabled ? `@ ` : ``}${getNumberCount(totalNotifications)}`} />
    </div>
  );
});
