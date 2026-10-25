import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { cn } from "@plane/utils";

export const RELEASE_TABS = [
  { key: "overview", label: "Overview", path: "overview" },
  { key: "scope", label: "Scope", path: "scope" },
  { key: "changelog", label: "Changelog", path: "changelog" },
] as const;

export const useActiveReleaseTab = () => {
  const pathname = usePathname();
  const { workspaceSlug, projectId, releaseId } = useParams();
  const baseHref = `/${workspaceSlug}/projects/${projectId}/releases/${releaseId}`;
  const activeTab = RELEASE_TABS.find((tab) => pathname.includes(`${baseHref}/${tab.path}`)) ?? RELEASE_TABS[0];
  return { baseHref, activeTab };
};

export function ProjectReleaseTabs() {
  const { baseHref, activeTab } = useActiveReleaseTab();

  return (
    <nav className="flex items-center gap-1 overflow-x-auto border-b border-subtle px-page-x" aria-label="Release">
      {RELEASE_TABS.map((tab) => (
        <Link
          key={tab.key}
          href={`${baseHref}/${tab.path}`}
          className={cn(
            "-mb-px border-b-2 border-transparent px-2.5 py-2 text-13 font-medium whitespace-nowrap text-secondary hover:text-primary",
            { "border-accent-strong text-primary": activeTab.key === tab.key }
          )}
          aria-current={activeTab.key === tab.key ? "page" : undefined}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
