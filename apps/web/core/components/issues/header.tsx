import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// icons
import { Circle, Import as ImportIcon } from "lucide-react";
// plane imports
import {
  EUserPermissions,
  EUserPermissionsLevel,
  SPACE_BASE_PATH,
  SPACE_BASE_URL,
  WORK_ITEM_TRACKER_ELEMENTS,
} from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Button } from "@plane/propel/button";
import { NewTabIcon, WorkItemsIcon } from "@plane/propel/icons";
import { Tooltip } from "@plane/propel/tooltip";
import { EIssuesStoreType } from "@plane/types";
import { Breadcrumbs, Header } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { CountChip } from "@/components/common/count-chip";
import { RefreshButton } from "@/components/common/refresh-button";
// constants
import { HeaderFilters } from "@/components/issues/filters";
// helpers
// hooks
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
import { usePlatformOS } from "@/hooks/use-platform-os";
// plane web imports
import { CommonProjectBreadcrumbs } from "@/components/breadcrumbs/common";
import { useIsProjectFrozen } from "@/components/project/use-project-frozen";
import { useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";

export const IssuesHeader = observer(function IssuesHeader() {
  // router
  const router = useAppRouter();
  const { workspaceSlug, projectId } = useParams();
  // store hooks
  const {
    issues: { getGroupIssueCount, fetchIssuesWithExistingPagination },
  } = useIssues(EIssuesStoreType.PROJECT);
  // i18n
  const { t } = useTranslation();

  const { currentProjectDetails, loader } = useProject();

  const { toggleCreateIssueModal } = useCommandPalette();
  const { allowPermissions } = useUserPermissions();
  const { isMobile } = usePlatformOS();

  const SPACE_APP_URL =
    (SPACE_BASE_URL.trim() === "" && typeof window !== "undefined" ? window.location.origin : SPACE_BASE_URL) +
    SPACE_BASE_PATH;
  const publishedURL = `${SPACE_APP_URL}/issues/${currentProjectDetails?.anchor}`;

  const issuesCount = getGroupIssueCount(undefined, undefined, false);
  // people whose teamspace can't create work items don't get the button
  const { canCreateWorkItems, canImportWorkItems } = useFeaturePermissions(workspaceSlug?.toString());
  // nothing is created in a project on hold
  const isFrozen = useIsProjectFrozen(projectId?.toString());
  const canUserCreateIssue =
    canCreateWorkItems &&
    !isFrozen &&
    allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.PROJECT);
  const canImport =
    canImportWorkItems &&
    !isFrozen &&
    allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.PROJECT);

  return (
    <Header>
      <Header.LeftItem>
        <div className="flex items-center gap-2.5">
          <Breadcrumbs onBack={() => router.back()} isLoading={loader === "init-loader"} className="flex-grow-0">
            <CommonProjectBreadcrumbs workspaceSlug={workspaceSlug?.toString()} projectId={projectId?.toString()} />
            <Breadcrumbs.Item
              component={
                <BreadcrumbLink
                  label="Work Items"
                  href={`/${workspaceSlug}/projects/${projectId}/issues/`}
                  icon={<WorkItemsIcon className="h-4 w-4 text-tertiary" />}
                  isLast
                />
              }
              isLast
            />
          </Breadcrumbs>
          {issuesCount && issuesCount > 0 ? (
            <Tooltip
              isMobile={isMobile}
              tooltipContent={`There are ${issuesCount} ${issuesCount > 1 ? "work items" : "work item"} in this project`}
              position="bottom"
            >
              <CountChip count={issuesCount} />
            </Tooltip>
          ) : null}
        </div>
        {currentProjectDetails?.anchor ? (
          <a
            href={publishedURL}
            className="group flex items-center gap-1.5 rounded-sm bg-accent-primary/10 px-2.5 py-1 text-11 font-medium text-accent-primary"
            target="_blank"
            rel="noopener noreferrer"
          >
            <Circle className="h-1.5 w-1.5 fill-accent-primary" strokeWidth={2} />
            {t("workspace_projects.network.public.title")}
            <NewTabIcon className="hidden h-3 w-3 group-hover:block" strokeWidth={2} />
          </a>
        ) : (
          <></>
        )}
      </Header.LeftItem>
      <Header.RightItem>
        {workspaceSlug && projectId && (
          <RefreshButton
            onRefresh={() =>
              fetchIssuesWithExistingPagination(workspaceSlug.toString(), projectId.toString(), "mutation")
            }
          />
        )}
        <div className="hidden gap-2 md:flex">
          <HeaderFilters
            projectId={projectId}
            currentProjectDetails={currentProjectDetails}
            workspaceSlug={workspaceSlug}
            canUserCreateIssue={canUserCreateIssue}
          />
        </div>
        {(canUserCreateIssue || canImport) && (
          <div className="flex items-center">
            {canUserCreateIssue && (
              <Button
                variant="primary"
                size="lg"
                className={cn(canImport && "rounded-r-none")}
                onClick={() => {
                  toggleCreateIssueModal(true, EIssuesStoreType.PROJECT);
                }}
                data-ph-element={WORK_ITEM_TRACKER_ELEMENTS.HEADER_ADD_BUTTON.WORK_ITEMS}
              >
                <div className="block sm:hidden">{t("issue.label", { count: 1 })}</div>
                <div className="hidden sm:block">{t("issue.add.label")}</div>
              </Button>
            )}
            {canImport && (
              <Tooltip tooltipContent="Import" position="bottom">
                <Button
                  variant="primary"
                  size="lg"
                  aria-label="Import"
                  className={cn("hidden px-2 md:flex", canUserCreateIssue && "rounded-l-none border-l border-white/30")}
                  onClick={() => router.push(`/${workspaceSlug}/projects/${projectId}/issues/import`)}
                >
                  <ImportIcon className="h-3.5 w-3.5" />
                </Button>
              </Tooltip>
            )}
          </div>
        )}
      </Header.RightItem>
    </Header>
  );
});
