import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { CalendarClock } from "lucide-react";
// components
import { SidebarNavItem } from "@/components/sidebar/sidebar-navigation";
// hooks
import { useAppTheme } from "@/hooks/store/use-app-theme";
// local
import { useApprovalsSummary } from "./use-approvals";

/** "Approvals" in the sidebar: for approvers while deadline approvals are on, and for anyone with a delay case. */
export const ApprovalsSidebarItem = observer(function ApprovalsSidebarItem() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const slug = workspaceSlug?.toString();
  const { data } = useApprovalsSummary(slug);
  const { toggleSidebar, isExtendedSidebarOpened, toggleExtendedSidebar } = useAppTheme();

  if (!slug || !data?.show) return null;

  const href = `/${slug}/approvals`;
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
          {data.badge > 0 && (
            <span
              className="rounded-full bg-danger-primary px-1.5 text-10 leading-4 font-semibold text-white"
              aria-label={`${data.badge} waiting on you`}
            >
              {data.badge}
            </span>
          )}
        </div>
      </SidebarNavItem>
    </Link>
  );
});
