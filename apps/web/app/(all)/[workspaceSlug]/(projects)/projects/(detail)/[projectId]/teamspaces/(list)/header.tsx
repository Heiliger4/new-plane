import { useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import { Search, X } from "lucide-react";
import { useParams } from "next/navigation";
// plane imports
import { EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { IconButton } from "@plane/propel/icon-button";
import { TeamsIcon } from "@plane/propel/icons";
import { EUserProjectRoles } from "@plane/types";
import { Breadcrumbs, Header } from "@plane/ui";
// components
import { CommonProjectBreadcrumbs } from "@/components/breadcrumbs/common";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";

export const ProjectTeamspacesListHeader = observer(function ProjectTeamspacesListHeader() {
  // router
  const router = useAppRouter();
  const { workspaceSlug, projectId } = useParams();
  // store hooks
  const { currentProjectDetails, loader } = useProject();
  const { allowPermissions } = useUserPermissions();
  const { toggleCreateModal, searchQuery, setSearchQuery } = useProjectTeamspace();
  const [isSearchOpen, setIsSearchOpen] = useState(searchQuery.length > 0);
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (isSearchOpen) searchInputRef.current?.focus();
  }, [isSearchOpen]);

  // the search is per visit; don't carry it to another project's list
  useEffect(() => () => setSearchQuery(""), [projectId, setSearchQuery]);
  // derived values
  const isAdmin = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT);

  if (!workspaceSlug || !projectId) return null;

  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs onBack={router.back} isLoading={loader === "init-loader"}>
          <CommonProjectBreadcrumbs workspaceSlug={workspaceSlug.toString()} projectId={projectId.toString()} />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label="Teamspaces"
                href={`/${workspaceSlug}/projects/${projectId}/teamspaces`}
                icon={<TeamsIcon className="h-4 w-4 text-tertiary" />}
                isLast
              />
            }
            isLast
          />
        </Breadcrumbs>
      </Header.LeftItem>
      {currentProjectDetails?.teamspace_view && (
        <Header.RightItem>
          {isSearchOpen ? (
            <div className="flex items-center gap-1 rounded-md border border-subtle px-2">
              <Search className="h-3.5 w-3.5 text-tertiary" />
              <input
                ref={searchInputRef}
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Escape") {
                    setSearchQuery("");
                    setIsSearchOpen(false);
                  }
                }}
                placeholder="Search teamspaces"
                aria-label="Search teamspaces"
                className="w-40 bg-transparent py-1 text-13 outline-none"
              />
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => {
                  setSearchQuery("");
                  setIsSearchOpen(false);
                }}
              >
                <X className="h-3.5 w-3.5 text-tertiary" />
              </button>
            </div>
          ) : (
            <IconButton
              variant="tertiary"
              size="lg"
              icon={Search}
              onClick={() => setIsSearchOpen(true)}
              aria-label="Search teamspaces"
            />
          )}
          {isAdmin && (
            <Button variant="primary" size="lg" onClick={() => toggleCreateModal(true)}>
              <div className="block sm:hidden">Enable</div>
              <div className="hidden sm:block">Enable teamspace</div>
            </Button>
          )}
        </Header.RightItem>
      )}
    </Header>
  );
});
