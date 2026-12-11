import { useContext, useState } from "react";
import { observer } from "mobx-react";
import { Clock } from "lucide-react";
// plane imports
import type { TNotificationDeadlineReport, TNotificationMention } from "@plane/types";
import { Avatar, Row } from "@plane/ui";
import { cn, calculateTimeAgo, renderFormattedDate, renderFormattedTime, getFileURL } from "@plane/utils";
// hooks
import { useWorkspaceNotifications } from "@/hooks/store/notifications";
import { useNotification } from "@/hooks/store/notifications/use-notification";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useAppRouter } from "@/hooks/use-app-router";
import { DeadlineReportNotification } from "@/components/deadlines/report-notification";
import { InboxPanelContext } from "@/components/workspace-notifications/panel-context";
// local imports
import { NotificationContent } from "./content";
import { NotificationOption } from "./options";

/** A team lead's or director's daily list of their teamspaces' idle people (entity_name "idle_people"). */
type TIdlePeopleAlert = { date: string; count: number; people: { member_id: string; name: string; url: string }[] };

/** Where a mention outside work items leads: the page, or the teamspace with the comment open */
export const mentionLink = (workspaceSlug: string, mention: TNotificationMention): string | undefined => {
  if (mention.kind === "page" && mention.page_id)
    return `/${workspaceSlug}/projects/${mention.project_id}/pages/${mention.page_id}`;
  if (mention.kind === "teamspace_comment" && mention.teamspace_id)
    return `/${workspaceSlug}/projects/${mention.project_id}/teamspaces/${mention.teamspace_id}${
      mention.comment_id ? `?comment=${mention.comment_id}` : ""
    }`;
  return undefined;
};

type TNotificationItem = {
  workspaceSlug: string;
  notificationId: string;
};

export const NotificationItem = observer(function NotificationItem(props: TNotificationItem) {
  const { workspaceSlug, notificationId } = props;
  // hooks
  const { currentSelectedNotificationId, setCurrentSelectedNotificationId } = useWorkspaceNotifications();
  const { asJson: notification, markNotificationAsRead } = useNotification(notificationId);
  const { getIsIssuePeeked, setPeekIssue } = useIssueDetail();
  const { getWorkspaceBySlug } = useWorkspace();
  const router = useAppRouter();
  // shown in the inbox panel: opening a notification goes to it and closes the panel
  const panel = useContext(InboxPanelContext);
  // states
  const [isSnoozeStateModalOpen, setIsSnoozeStateModalOpen] = useState(false);
  const [customSnoozeModal, setCustomSnoozeModal] = useState(false);

  // derived values
  const projectId = notification?.project || undefined;
  const issueId = notification?.data?.issue?.id || undefined;
  const workspace = getWorkspaceBySlug(workspaceSlug);

  const notificationField = notification?.data?.issue_activity?.field || undefined;
  const notificationTriggeredBy = notification.triggered_by_details || undefined;
  // a mention in a page or a teamspace discussion (not a work item)
  const mention = notification?.data?.mention;
  // a defect or ticket assigned to the person: opens it in the Issue tracker
  const defect = notification?.data?.defect;
  const mentionHref = mention
    ? mentionLink(workspaceSlug, mention)
    : defect
      ? `/${workspaceSlug}/projects/${defect.project_id}/qa/defects/bugs/${defect.id}`
      : undefined;

  const handleNotificationIssuePeekOverview = async () => {
    if (panel && workspaceSlug && issueId && !isSnoozeStateModalOpen && !customSnoozeModal) {
      const issue = notification?.data?.issue;
      if (notification.read_at === null) {
        try {
          await markNotificationAsRead(workspaceSlug);
        } catch (error) {
          console.error(error);
        }
      }
      // navigate first: closing the panel unmounts this card
      router.push(
        issue?.identifier && issue?.sequence_id
          ? `/${workspaceSlug}/browse/${issue.identifier}-${issue.sequence_id}/`
          : `/${workspaceSlug}/projects/${projectId}/issues/${issueId}`
      );
      panel.close();
      return;
    }
    if (workspaceSlug && projectId && issueId && !isSnoozeStateModalOpen && !customSnoozeModal) {
      setPeekIssue(undefined);
      setCurrentSelectedNotificationId(notificationId);

      // make the notification as read
      if (notification.read_at === null) {
        try {
          await markNotificationAsRead(workspaceSlug);
        } catch (error) {
          console.error(error);
        }
      }

      if (notification?.is_inbox_issue === false) {
        if (!getIsIssuePeeked(issueId)) {
          setPeekIssue({ workspaceSlug, projectId, issueId });
        }
      }
    }
  };

  const handleOpenMention = async () => {
    if (!mentionHref || isSnoozeStateModalOpen || customSnoozeModal) return;
    setCurrentSelectedNotificationId(notificationId);
    if (notification.read_at === null) {
      try {
        await markNotificationAsRead(workspaceSlug);
      } catch (error) {
        console.error(error);
      }
    }
    router.push(mentionHref);
    // after navigating: closing the panel unmounts this card
    panel?.close();
  };

  // the evening report of the day's missed deadlines: one notification for several work items, in no one project
  // (a team lead's idle people alert shows in the same card)
  const idleAlert = (notification?.data as { idle_people?: TIdlePeopleAlert } | undefined)?.idle_people;
  const report: TNotificationDeadlineReport | undefined =
    notification?.data?.deadline_report ??
    (idleAlert
      ? { date: idleAlert.date, count: 0, items: [], idle: idleAlert.people, idle_count: idleAlert.count }
      : undefined);
  if (report && workspaceSlug && notification?.id)
    return (
      <DeadlineReportNotification
        workspaceSlug={workspaceSlug}
        notificationId={notification.id}
        report={report}
        variant={idleAlert ? "idle" : "report"}
        options={
          <NotificationOption
            workspaceSlug={workspaceSlug}
            notificationId={notification.id}
            isSnoozeStateModalOpen={isSnoozeStateModalOpen}
            setIsSnoozeStateModalOpen={setIsSnoozeStateModalOpen}
            customSnoozeModal={customSnoozeModal}
            setCustomSnoozeModal={setCustomSnoozeModal}
          />
        }
      />
    );

  if (
    !workspaceSlug ||
    !notificationId ||
    !notification?.id ||
    (!notificationField && !mentionHref) ||
    !workspace?.id ||
    !projectId
  )
    return <></>;

  return (
    <Row
      className={cn(
        "group relative flex cursor-pointer items-center gap-2 border-b border-subtle py-4 transition-all",
        {
          "bg-layer-1/30": currentSelectedNotificationId === notification?.id,
          "bg-accent-primary/5": notification.read_at === null,
        }
      )}
      onClick={mention || defect ? handleOpenMention : handleNotificationIssuePeekOverview}
    >
      {notification.read_at === null && (
        <div className="absolute top-[50%] left-2 h-1.5 w-1.5 flex-shrink-0 rounded-full bg-accent-primary" />
      )}

      <div className="relative flex w-full gap-2">
        <div className="relative flex h-12 w-12 flex-shrink-0 items-center justify-center rounded-full bg-layer-1">
          {notificationTriggeredBy && (
            <Avatar
              name={notificationTriggeredBy.display_name || notificationTriggeredBy?.first_name}
              src={getFileURL(notificationTriggeredBy.avatar_url)}
              size={42}
              shape="circle"
              className="bg-layer-1 text-body-sm-medium"
            />
          )}
        </div>

        <div className="-mt-2 w-full space-y-1">
          <div className="relative flex h-8 items-center gap-3">
            <div className="line-clamp-1 w-full truncate overflow-hidden text-body-xs-medium break-all whitespace-normal text-primary">
              {defect ? (
                <span>
                  <span className="text-primary">
                    {notificationTriggeredBy?.display_name || notificationTriggeredBy?.first_name || "Someone"}
                  </span>
                  <span className="font-normal text-secondary"> assigned you the {defect.noun}</span>
                </span>
              ) : mention ? (
                <span>
                  <span className="text-primary">
                    {notificationTriggeredBy?.display_name || notificationTriggeredBy?.first_name || "Someone"}
                  </span>
                  <span className="font-normal text-secondary">
                    {mention.kind === "page" ? " mentioned you in the page " : " mentioned you in the "}
                  </span>
                  <span className="text-primary">{mention.name}</span>
                  {mention.kind === "teamspace_comment" && (
                    <span className="font-normal text-secondary"> teamspace discussion</span>
                  )}
                </span>
              ) : (
                <NotificationContent
                  notification={notification}
                  workspaceId={workspace.id}
                  workspaceSlug={workspaceSlug}
                  projectId={projectId}
                />
              )}
            </div>
            <NotificationOption
              workspaceSlug={workspaceSlug}
              notificationId={notification?.id}
              isSnoozeStateModalOpen={isSnoozeStateModalOpen}
              setIsSnoozeStateModalOpen={setIsSnoozeStateModalOpen}
              customSnoozeModal={customSnoozeModal}
              setCustomSnoozeModal={setCustomSnoozeModal}
            />
          </div>

          <div className="relative flex items-center gap-3 text-caption-sm-regular text-secondary">
            <div className="line-clamp-1 w-full truncate overflow-hidden break-words whitespace-normal">
              {defect ? (
                <>
                  {defect.key}&nbsp;{defect.title}
                </>
              ) : mention ? (
                mention.excerpt
              ) : (
                <>
                  {notification?.data?.issue?.identifier}-{notification?.data?.issue?.sequence_id}&nbsp;
                  {notification?.data?.issue?.name}
                </>
              )}
            </div>
            <div className="flex-shrink-0">
              {notification?.snoozed_till ? (
                <p className="flex flex-shrink-0 items-center justify-end gap-x-1 text-tertiary">
                  <Clock className="h-4 w-4" />
                  <span>
                    Till {renderFormattedDate(notification.snoozed_till)},&nbsp;
                    {renderFormattedTime(notification.snoozed_till, "12-hour")}
                  </span>
                </p>
              ) : (
                <p className="mt-auto flex-shrink-0 text-tertiary">
                  {notification.created_at && calculateTimeAgo(notification.created_at)}
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </Row>
  );
});
