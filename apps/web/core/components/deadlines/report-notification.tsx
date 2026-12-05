import { useContext, useState } from "react";
import { observer } from "mobx-react";
import { ChevronDown, ClipboardList } from "lucide-react";
// plane imports
import type { TNotificationDeadlineReport } from "@plane/types";
import { Row } from "@plane/ui";
import { calculateTimeAgo, cn, renderFormattedDate } from "@plane/utils";
// components
import { InboxPanelContext } from "@/components/workspace-notifications/panel-context";
// hooks
import { useNotification } from "@/hooks/store/notifications/use-notification";
import { useAppRouter } from "@/hooks/use-app-router";

/**
 * The evening report of the day's missed deadlines, as one notification: a click unfolds the work items (the
 * person's own first), each of which opens the work item.
 */
export const DeadlineReportNotification = observer(function DeadlineReportNotification(props: {
  workspaceSlug: string;
  notificationId: string;
  report: TNotificationDeadlineReport;
  options: React.ReactNode;
}) {
  const { workspaceSlug, notificationId, report, options } = props;
  const { asJson: notification, markNotificationAsRead } = useNotification(notificationId);
  const router = useAppRouter();
  const panel = useContext(InboxPanelContext);
  const [open, setOpen] = useState(false);

  const unread = notification.read_at === null;
  const items = report.items ?? [];
  const more = Math.max(report.count - items.length, 0);
  const mine = items.filter((item) => item.mine).length;
  const idle = report.idle ?? [];

  const toggle = async () => {
    setOpen((value) => !value);
    if (unread) {
      try {
        await markNotificationAsRead(workspaceSlug);
      } catch (error) {
        console.error(error);
      }
    }
  };

  const openItem = (key: string) => {
    router.push(`/${workspaceSlug}/browse/${key}/`);
    panel?.close();
  };

  return (
    <Row
      className={cn("relative border-b border-subtle py-4 transition-all", {
        "bg-accent-primary/5": unread,
      })}
    >
      {unread && (
        <div className="absolute top-[34px] left-2 h-1.5 w-1.5 flex-shrink-0 rounded-full bg-accent-primary" />
      )}
      <div className="flex w-full gap-2">
        <div className="grid size-12 flex-shrink-0 place-items-center rounded-full bg-danger-subtle text-danger-primary">
          <ClipboardList className="size-5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-start gap-2">
            <button type="button" onClick={() => void toggle()} className="min-w-0 flex-1 text-left">
              <p className="text-body-xs-medium text-primary">
                Daily report:{" "}
                {report.count > 0 && (
                  <>
                    <span className="text-danger-primary">{report.count}</span>{" "}
                    {report.count === 1 ? "work item missed its" : "work items missed their"} deadline
                  </>
                )}
                {report.count > 0 && idle.length > 0 && " · "}
                {idle.length > 0 && (
                  <>
                    <span className="text-accent-primary">{report.idle_count ?? idle.length}</span> idle
                  </>
                )}
              </p>
              <p className="mt-0.5 flex items-center gap-1 text-caption-sm-regular text-secondary">
                <span className="truncate">
                  {renderFormattedDate(report.date)}
                  {mine > 0 && ` · ${mine} yours`}
                  {items.length > 0 && " · "}
                  {items
                    .slice(0, 4)
                    .map((item) => item.key)
                    .join(", ")}
                  {report.count > 4 && "…"}
                </span>
                <ChevronDown
                  className={cn("size-3.5 flex-shrink-0 transition-transform", { "rotate-180": open })}
                  aria-hidden
                />
              </p>
            </button>
            {options}
          </div>
          {open && (
            <ul className="mt-2 divide-y divide-subtle overflow-hidden rounded-md border border-subtle bg-surface-1">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => openItem(item.key)}
                    className="flex w-full items-start gap-2 px-2.5 py-1.5 text-left hover:bg-layer-1"
                  >
                    <span className="mt-px flex-shrink-0 text-11 font-semibold text-danger-primary">{item.key}</span>
                    <span className="min-w-0 flex-1">
                      <span className="line-clamp-2 text-12 text-primary">{item.name}</span>
                      <span
                        className={cn("block truncate text-11", {
                          "font-medium text-accent-primary": item.mine,
                          "text-tertiary": !item.mine,
                        })}
                      >
                        {item.mine ? "Yours" : item.owners.join(", ") || "Unassigned"}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
              {more > 0 && <li className="px-2.5 py-1.5 text-11 text-tertiary">… and {more} more</li>}
              {idle.length > 0 && (
                <li className="px-2.5 py-2">
                  <span className="mb-1.5 block text-11 font-semibold text-tertiary">Idle · no open work</span>
                  <span className="flex flex-wrap gap-1.5">
                    {idle.map((person) => (
                      <button
                        key={person.member_id}
                        type="button"
                        onClick={() => {
                          router.push(`/${workspaceSlug}/profile/${person.member_id}`);
                          panel?.close();
                        }}
                        className="rounded-full border border-subtle px-2 py-0.5 text-12 text-primary hover:bg-layer-1"
                      >
                        {person.name}
                      </button>
                    ))}
                  </span>
                </li>
              )}
            </ul>
          )}
          <p className="mt-1 text-caption-sm-regular text-tertiary">
            {notification.created_at && calculateTimeAgo(notification.created_at)}
          </p>
        </div>
      </div>
    </Row>
  );
});
