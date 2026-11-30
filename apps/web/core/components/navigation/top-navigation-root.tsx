// components
import { observer } from "mobx-react";
import { useParams, usePathname, useSearchParams } from "next/navigation";
import { cn } from "@plane/utils";
import { TopNavPowerK } from "@/components/navigation";
import { UserMenuRoot } from "@/components/workspace/sidebar/user-menu-root";
import { WorkspaceMenuRoot } from "@/components/workspace/sidebar/workspace-menu-root";
import { useAppRailPreferences } from "@/hooks/use-navigation-preferences";
import { Tooltip } from "@plane/propel/tooltip";
import { AppSidebarItem } from "@/components/sidebar/sidebar-item";
import { InboxIcon } from "@plane/propel/icons";
import useSWR from "swr";
import { useCallback, useEffect, useState } from "react";
import { InboxPanel } from "@/components/workspace-notifications/panel";
import { useWorkspaceNotifications } from "@/hooks/store/notifications";
import { useApprovalsSummary } from "@/components/deadlines/use-approvals";
import { inboxReturnPath, isInboxPath, rememberInboxReturn } from "@/hooks/use-inbox-return";

export const TopNavigationRoot = observer(function TopNavigationRoot() {
  // router
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  // the inbox icon opens the inbox, and closes it again (back to where it was opened from)
  const isInboxOpen = isInboxPath(pathname);
  const [isPanelOpen, setIsPanelOpen] = useState(false);
  const closePanel = useCallback(() => setIsPanelOpen(false), []);
  // going somewhere else (e.g. opening a notification) closes the panel
  useEffect(() => setIsPanelOpen(false), [pathname]);
  const slug = workspaceSlug?.toString() ?? "";

  // store hooks
  const { unreadNotificationsCount, getUnreadNotificationsCount } = useWorkspaceNotifications();
  const { preferences } = useAppRailPreferences();

  const showLabel = preferences.displayMode === "icon_with_label";

  // Fetch notification count
  useSWR(
    workspaceSlug ? "WORKSPACE_UNREAD_NOTIFICATION_COUNT" : null,
    workspaceSlug ? () => getUnreadNotificationsCount(workspaceSlug.toString()) : null
  );

  // Calculate notification count
  const isMentionsEnabled = unreadNotificationsCount.mention_unread_notifications_count > 0;
  // delay cases waiting on the person count as notifications too
  const { data: approvals } = useApprovalsSummary(slug || undefined);
  const totalNotifications =
    (isMentionsEnabled
      ? unreadNotificationsCount.mention_unread_notifications_count
      : unreadNotificationsCount.total_unread_notifications_count) +
    (approvals?.waiting_on_me ?? 0) +
    (approvals?.to_justify ?? 0);

  const inboxIcon = (
    <div className="relative">
      <InboxIcon className="size-5" />
      {totalNotifications > 0 && <span className="absolute top-0 right-0 size-2 rounded-full bg-danger-primary" />}
    </div>
  );

  return (
    <div
      className={cn("z-[27] flex min-h-10 w-full items-center gap-2 bg-canvas px-3.5 transition-all duration-300", {
        "px-2": !showLabel,
      })}
    >
      {/* Workspace Menu */}
      {/* min-w-0: a long workspace name shortens with "…" instead of pushing the bar past a phone's screen */}
      <div className="min-w-0 flex-1 shrink-0">
        <WorkspaceMenuRoot variant="top-navigation" />
      </div>
      {/* Power K Search */}
      <div className="shrink-0">
        <TopNavPowerK />
      </div>
      {/* Additional Actions */}
      {/* on a phone it takes only its icons' room, so the workspace name keeps the rest */}
      <div className="flex shrink-0 items-center justify-end gap-1 sm:flex-1">
        <Tooltip tooltipContent={isInboxOpen || isPanelOpen ? "Close inbox" : "Inbox"} position="bottom">
          {isInboxOpen ? (
            // on the full inbox page the icon goes back to where it was opened from
            <AppSidebarItem variant="link" item={{ href: inboxReturnPath(slug), icon: inboxIcon, isActive: true }} />
          ) : (
            // elsewhere it opens the inbox as a panel over the page (and closes it again)
            <AppSidebarItem
              variant="button"
              item={{
                icon: inboxIcon,
                isActive: isPanelOpen,
                onClick: () => {
                  if (!isPanelOpen && pathname)
                    rememberInboxReturn(`${pathname}${searchParams?.toString() ? `?${searchParams.toString()}` : ""}`);
                  setIsPanelOpen(!isPanelOpen);
                },
              }}
            />
          )}
        </Tooltip>
        {slug && <InboxPanel workspaceSlug={slug} isOpen={isPanelOpen} onClose={closePanel} />}
        <div className="flex size-8 items-center justify-center rounded-md hover:bg-layer-1-hover">
          <UserMenuRoot />
        </div>
      </div>
    </div>
  );
});
