import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { CalendarClock } from "lucide-react";
// components
import { SidebarNavItem } from "@/components/sidebar/sidebar-navigation";
// hooks
import { useAppTheme } from "@/hooks/store/use-app-theme";
// local
import { useApprovalsSummary, useSeenApprovals } from "./use-approvals";

/** "Approvals" in the sidebar: for approvers while deadline approvals are on, and for anyone with a delay case. */
export const ApprovalsSidebarItem = observer(function ApprovalsSidebarItem() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const slug = workspaceSlug?.toString();
  const { data } = useApprovalsSummary(slug);
  const { unseen } = useSeenApprovals(slug);
  const { toggleSidebar, isExtendedSidebarOpened, toggleExtendedSidebar } = useAppTheme();

  if (!slug || !data?.show) return null;

  const href = `/${slug}/approvals`;
  // only what the person hasn't seen yet
  const badge = data.waiting_on_me_ids
    ? unseen(data.waiting_on_me_ids) + unseen(data.to_justify_ids) + unseen(data.deadline_change_ids)
    : data.badge;
  return (
    <Link
      href={href}
      onClick={() => {
        if (window.innerWidth < 768) toggleSidebar();
        if (isExtendedSidebarOpened) toggleExtendedSidebar(false);
      }}
    >
      <SidebarNavItem isActive={pathname.startsWith(href)}>
        <div className="flex w-full items-center gap-1.5 py-[1px]">
          <CalendarClock className="size-4 flex-shrink-0" />
          <p className="flex-1 text-13 leading-5 font-medium">Approvals</p>
          {badge > 0 && (
            <span
              className="rounded-full bg-danger-primary px-1.5 text-10 leading-4 font-semibold text-white"
              aria-label={`${badge} new`}
            >
              {badge}
            </span>
          )}
        </div>
      </SidebarNavItem>
    </Link>
  );
});
