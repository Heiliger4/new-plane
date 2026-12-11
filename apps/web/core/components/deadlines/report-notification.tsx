import { useContext, useState } from "react";
import { observer } from "mobx-react";
import { ChevronDown, ClipboardList, UserRoundX } from "lucide-react";
// plane imports
import type { TNotificationDeadlineReport, TNotificationDeadlineReportItem } from "@plane/types";
import { Row } from "@plane/ui";
import { calculateTimeAgo, cn, renderFormattedDate } from "@plane/utils";
// components
import { InboxPanelContext } from "@/components/workspace-notifications/panel-context";
// hooks
import { useNotification } from "@/hooks/store/notifications/use-notification";
import { useAppRouter } from "@/hooks/use-app-router";

/** One work item of the report: its key, name, owner and team lead (and for overdue ones, how late). */
function ReportItem(props: { item: TNotificationDeadlineReportItem; onOpen: (key: string) => void }) {
  const { item, onOpen } = props;
  const leads = item.team_leads ?? [];
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(item.key)}
        className="flex w-full items-start gap-2 px-2.5 py-1.5 text-left hover:bg-layer-1"
      >
        <span className="mt-px flex-shrink-0 text-11 font-semibold text-danger-primary">{item.key}</span>
        <span className="min-w-0 flex-1">
          <span className="line-clamp-2 text-12 text-primary">{item.name}</span>
          <span className="block truncate text-11 text-tertiary">
            <span className={cn({ "font-medium text-accent-primary": item.mine })}>
              {item.mine ? "Yours" : item.owners.join(", ") || "Unassigned"}
            </span>
            {leads.length > 0 && ` · Lead ${leads.join(", ")}`}
          </span>
        </span>
        {!!item.days_late && (
          <span className="flex-shrink-0 text-11 font-medium text-danger-primary">{item.days_late}d late</span>
        )}
      </button>
    </li>
  );
}

function SectionTitle(props: { children: React.ReactNode }) {
  return <li className="bg-layer-1 px-2.5 py-1 text-11 font-semibold text-tertiary">{props.children}</li>;
}

/**
 * The evening deadlines report, as one notification: a click unfolds the day's missed work items (the person's own
 * first), what is still overdue, and idle people; each work item opens it.
 */
export const DeadlineReportNotification = observer(function DeadlineReportNotification(props: {
  workspaceSlug: string;
  notificationId: string;
  report: TNotificationDeadlineReport;
  options: React.ReactNode;
  /** the idle people alert uses the same card */
  variant?: "report" | "idle";
}) {
  const { workspaceSlug, notificationId, report, options, variant = "report" } = props;
  const Icon = variant === "idle" ? UserRoundX : ClipboardList;
  const { asJson: notification, markNotificationAsRead } = useNotification(notificationId);
  const router = useAppRouter();
  const panel = useContext(InboxPanelContext);
  const [open, setOpen] = useState(false);

  const unread = notification.read_at === null;
  const items = report.items ?? [];
  const more = Math.max(report.count - items.length, 0);
  const mine = items.filter((item) => item.mine).length;
  const idle = report.idle ?? [];
  const overdue = report.overdue ?? [];
  const overdueCount = report.overdue_count ?? overdue.length;
  const overdueMore = Math.max(overdueCount - overdue.length, 0);
  // the keys in the one-line preview: today's first, then the overdue ones
  const listed = [...items, ...overdue];
  const parts = [
    report.count > 0 && { count: report.count, label: "missed today", tone: "text-danger-primary" },
    overdueCount > 0 && { count: overdueCount, label: "overdue", tone: "text-danger-primary" },
    idle.length > 0 && { count: report.idle_count ?? idle.length, label: "idle", tone: "text-accent-primary" },
  ].filter((part): part is { count: number; label: string; tone: string } => !!part);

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
          <Icon className="size-5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-start gap-2">
            <button type="button" onClick={() => void toggle()} className="min-w-0 flex-1 text-left">
              <p className="text-body-xs-medium text-primary">
                {variant === "idle" ? "Idle people" : "Deadlines report"}
                {parts.map((part) => (
                  <span key={part.label}>
                    {" · "}
                    <span className={part.tone}>{part.count}</span> {part.label}
                  </span>
                ))}
              </p>
              <p className="mt-0.5 flex items-center gap-1 text-caption-sm-regular text-secondary">
                <span className="truncate">
                  {renderFormattedDate(report.date)}
                  {mine > 0 && ` · ${mine} yours`}
                  {listed.length > 0 && " · "}
                  {listed
                    .slice(0, 4)
                    .map((item) => item.key)
                    .join(", ")}
                  {report.count + overdueCount > 4 && "…"}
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
              {items.length > 0 && <SectionTitle>Missed today</SectionTitle>}
              {items.map((item) => (
                <ReportItem key={item.id} item={item} onOpen={openItem} />
              ))}
              {more > 0 && <li className="px-2.5 py-1.5 text-11 text-tertiary">… and {more} more</li>}
              {overdue.length > 0 && <SectionTitle>Overdue</SectionTitle>}
              {overdue.map((item) => (
                <ReportItem key={`late-${item.id}`} item={item} onOpen={openItem} />
              ))}
              {overdueMore > 0 && <li className="px-2.5 py-1.5 text-11 text-tertiary">… and {overdueMore} more</li>}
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
