import Link from "next/link";
import { cn } from "@plane/utils";
import { TEAMSPACE_TABS, useActiveTeamspaceTab } from "./header";

/** Tab strip shown on small screens, where the breadcrumb section switcher is hard to reach. */
export function ProjectTeamspaceMobileTabs() {
  const { baseHref, activeTab } = useActiveTeamspaceTab();

  return (
    <nav className="flex items-center gap-1 overflow-x-auto border-b border-subtle px-page-x py-2 md:hidden">
      {TEAMSPACE_TABS.map((tab) => (
        <Link
          key={tab.key}
          href={tab.path ? `${baseHref}/${tab.path}` : baseHref}
          className={cn("rounded-md px-2.5 py-1 text-13 whitespace-nowrap text-secondary", {
            "bg-layer-1 text-primary": activeTab.key === tab.key,
          })}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
