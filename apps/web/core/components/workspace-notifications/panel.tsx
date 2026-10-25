import { useCallback, useEffect, useMemo, useRef } from "react";
import { createPortal } from "react-dom";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Maximize2, X } from "lucide-react";
// plane imports
import type { TNotificationTab } from "@plane/constants";
import { ENotificationLoader, ENotificationQueryParamType, NOTIFICATION_TABS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { cn, getNumberCount } from "@plane/utils";
// components
import { CountChip } from "@/components/common/count-chip";
// hooks
import { useWorkspaceNotifications } from "@/hooks/store/notifications";
import { useWorkspace } from "@/hooks/store/use-workspace";
// local imports
import { NotificationCardListRoot } from "./notification-card/root";
import { InboxPanelContext } from "./panel-context";
import { NotificationEmptyState } from "./sidebar/empty-state";
import { AppliedFilters } from "./sidebar/filters/applied-filter";
import { NotificationSidebarHeaderOptions } from "./sidebar/header/options";
import { NotificationsLoader } from "./sidebar/loader";

const REFRESH_MS = 30_000;

type Props = {
  workspaceSlug: string;
  isOpen: boolean;
  onClose: () => void;
};

/** The inbox as a panel over the current page (the full inbox page stays at /<workspace>/notifications/) */
export const InboxPanel = observer(function InboxPanel(props: Props) {
  const { workspaceSlug, isOpen, onClose } = props;
  const { t } = useTranslation();
  const { getWorkspaceBySlug } = useWorkspace();
  const {
    loader,
    unreadNotificationsCount,
    notificationIdsByWorkspaceId,
    currentNotificationTab,
    setCurrentNotificationTab,
    getNotifications,
  } = useWorkspaceNotifications();
  const panelRef = useRef<HTMLDivElement>(null);
  const panelContext = useMemo(() => ({ close: onClose }), [onClose]);
  const workspace = getWorkspaceBySlug(workspaceSlug);
  const notificationIds = workspace ? notificationIdsByWorkspaceId(workspace.id) : undefined;

  // fetched while open, and kept fresh
  useSWR(
    isOpen && workspaceSlug ? `WORKSPACE_NOTIFICATION_PANEL_${workspaceSlug}` : null,
    () =>
      getNotifications(
        workspaceSlug,
        notificationIds ? ENotificationLoader.MUTATION_LOADER : ENotificationLoader.INIT_LOADER,
        notificationIds ? ENotificationQueryParamType.CURRENT : ENotificationQueryParamType.INIT
      ),
    { refreshInterval: REFRESH_MS, revalidateOnFocus: true }
  );

  // Esc closes (unless a menu or dialog inside is open); focus moves into the panel
  useEffect(() => {
    if (!isOpen) return;
    panelRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (document.querySelector("[role=dialog]:not([data-inbox-panel])")) return;
      onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  const handleTab = useCallback(
    (tab: TNotificationTab) => {
      if (tab !== currentNotificationTab) setCurrentNotificationTab(tab);
    },
    [currentNotificationTab, setCurrentNotificationTab]
  );

  if (!isOpen || typeof document === "undefined") return null;

  return createPortal(
    <div className="fixed inset-0 z-[40]">
      <style>{`@keyframes inbox-panel-in { from { transform: translateX(24px); opacity: 0 } to { transform: none; opacity: 1 } }`}</style>
      {/* clicking outside closes */}
      <button
        type="button"
        aria-label="Close inbox"
        className="absolute inset-0 h-full w-full cursor-default bg-black/30 backdrop-blur-[1px]"
        onClick={onClose}
      />
      <div
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label="Inbox"
        data-inbox-panel
        className="shadow-2xl absolute top-0 right-0 flex h-full w-full max-w-[440px] flex-col border-l border-subtle bg-surface-1 outline-none"
        style={{ animation: "inbox-panel-in 180ms ease-out" }}
      >
        <div className="flex h-12 flex-shrink-0 items-center gap-2 border-b border-subtle px-4">
          <span className="text-14 font-semibold text-primary">{t("notification.label")}</span>
          <div className="ml-auto flex items-center gap-1">
            <NotificationSidebarHeaderOptions workspaceSlug={workspaceSlug} />
            <Link
              href={`/${workspaceSlug}/notifications/`}
              onClick={onClose}
              title="Open the full inbox"
              className="grid size-7 place-items-center rounded-md text-secondary hover:bg-layer-1-hover hover:text-primary"
            >
              <Maximize2 className="size-3.5" />
            </Link>
            <button
              type="button"
              onClick={onClose}
              title="Close (Esc)"
              className="grid size-7 place-items-center rounded-md text-secondary hover:bg-layer-1-hover hover:text-primary"
            >
              <X className="size-4" />
            </button>
          </div>
        </div>

        <div className="flex h-10 flex-shrink-0 items-stretch border-b border-subtle px-2" role="tablist">
          {NOTIFICATION_TABS.map((tab) => {
            const active = currentNotificationTab === tab.value;
            const count = tab.count(unreadNotificationsCount);
            return (
              <button
                key={tab.value}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => handleTab(tab.value)}
                className={cn(
                  "relative flex items-center gap-1 px-3 text-12 font-medium transition-colors",
                  active ? "text-accent-primary" : "text-secondary hover:text-primary"
                )}
              >
                {t(tab.i18n_label)}
                {count > 0 && <CountChip count={getNumberCount(count)} />}
                {active && <span className="absolute right-0 bottom-0 left-0 h-0.5 rounded-t bg-accent-primary" />}
              </button>
            );
          })}
        </div>

        <AppliedFilters workspaceSlug={workspaceSlug} />

        <div className="min-h-0 flex-1 overflow-y-auto">
          {loader === ENotificationLoader.INIT_LOADER ? (
            <NotificationsLoader />
          ) : notificationIds && notificationIds.length > 0 && workspace ? (
            <InboxPanelContext.Provider value={panelContext}>
              <NotificationCardListRoot workspaceSlug={workspaceSlug} workspaceId={workspace.id} />
            </InboxPanelContext.Provider>
          ) : (
            <div className="flex h-full items-center justify-center p-6">
              <NotificationEmptyState currentNotificationTab={currentNotificationTab} />
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
});
