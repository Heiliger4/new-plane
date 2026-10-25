import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { LayoutDashboard } from "lucide-react";
// components
import { SidebarNavItem } from "@/components/sidebar/sidebar-navigation";
import {
  EXECUTIVE_DASHBOARD_PERMISSION,
  useFeaturePermissions,
} from "@/components/workspace-roles/use-feature-permissions";
// hooks
import { useAppTheme } from "@/hooks/store/use-app-theme";

/** "Dashboard" in the sidebar, shown only when the user's role has View Executive Dashboard. */
export const ExecutiveDashboardSidebarItem = observer(function ExecutiveDashboardSidebarItem() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const slug = workspaceSlug?.toString();
  const { hasPermission } = useFeaturePermissions(slug);
  const { toggleSidebar, isExtendedSidebarOpened, toggleExtendedSidebar } = useAppTheme();

  if (!slug || !hasPermission(EXECUTIVE_DASHBOARD_PERMISSION)) return null;

  const href = `/${slug}/dashboard`;
  return (
    <Link
      href={href}
      onClick={() => {
        if (window.innerWidth < 768) toggleSidebar();
        if (isExtendedSidebarOpened) toggleExtendedSidebar(false);
      }}
    >
      <SidebarNavItem isActive={pathname.startsWith(href)}>
        <div className="flex items-center gap-1.5 py-[1px]">
          <LayoutDashboard className="size-4 flex-shrink-0" />
          <p className="text-13 leading-5 font-medium">Dashboard</p>
        </div>
      </SidebarNavItem>
    </Link>
  );
});
