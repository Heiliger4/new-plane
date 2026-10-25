import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
// components
import { GriffinIcon } from "@/components/ceo-assistant/griffin-icon";
import { SidebarNavItem } from "@/components/sidebar/sidebar-navigation";
import { ASSISTANT_PERMISSION, useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
// hooks
import { useAppTheme } from "@/hooks/store/use-app-theme";

/** "Griffin", the AI assistant, in the sidebar, shown only to the C-Suite. */
export const CEOAssistantSidebarItem = observer(function CEOAssistantSidebarItem() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const slug = workspaceSlug?.toString();
  const { hasPermission } = useFeaturePermissions(slug);
  const { toggleSidebar, isExtendedSidebarOpened, toggleExtendedSidebar } = useAppTheme();

  if (!slug || !hasPermission(ASSISTANT_PERMISSION)) return null;

  const href = `/${slug}/assistant`;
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
          <GriffinIcon className="size-4 flex-shrink-0" />
          <p className="text-13 leading-5 font-medium">Griffin</p>
        </div>
      </SidebarNavItem>
    </Link>
  );
});
