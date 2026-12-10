import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { ISSUE_DISPLAY_FILTERS_BY_PAGE } from "@plane/constants";
import { EIssueLayoutTypes, EIssuesStoreType } from "@plane/types";
import { Spinner } from "@plane/ui";
// components
import { IssuePeekOverview } from "@/components/issues/peek-overview";
import { CalendarLayout } from "@/components/issues/issue-layouts/calendar/roots/project-root";
import { BaseGanttRoot } from "@/components/issues/issue-layouts/gantt";
import { KanBanLayout } from "@/components/issues/issue-layouts/kanban/roots/project-root";
import { ListLayout } from "@/components/issues/issue-layouts/list/roots/project-root";
import { ProjectSpreadsheetLayout } from "@/components/issues/issue-layouts/spreadsheet/roots/project-root";
import { useTeamBoardLabels } from "@/components/project-workflow/board-labels";
import { ProjectLevelWorkItemFiltersHOC } from "@/components/work-item-filters/filters-hoc/project-level";
import { WorkItemFiltersRow } from "@/components/work-item-filters/filters-row";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { IssuesStoreContext } from "@/hooks/use-issue-layout-store";
// store
import { getTeamspaceFilterKey } from "@/store/issue/project-teamspace";
// local imports
import { TeamspaceWorkItemsToolbar } from "./toolbar";

function TeamspaceWorkItemsLayout(props: { activeLayout: EIssueLayoutTypes | undefined }) {
  switch (props.activeLayout) {
    case EIssueLayoutTypes.LIST:
      return <ListLayout />;
    case EIssueLayoutTypes.KANBAN:
      return <KanBanLayout />;
    case EIssueLayoutTypes.CALENDAR:
      return <CalendarLayout />;
    case EIssueLayoutTypes.GANTT:
      return <BaseGanttRoot />;
    case EIssueLayoutTypes.SPREADSHEET:
      return <ProjectSpreadsheetLayout />;
    default:
      return null;
  }
}

type Props = {
  workspaceSlug: string;
  projectId: string;
  teamspaceId: string;
  /** open saved teamspace view, if any */
  viewId?: string;
  toolbarActions?: React.ReactNode;
};

/**
 * The project work item layouts (list, board, calendar, table, timeline) fed by the
 * teamspace work items store, so only work items assigned to teamspace members are shown.
 */
export const TeamspaceWorkItemsLayoutRoot = observer(function TeamspaceWorkItemsLayoutRoot(props: Props) {
  const { workspaceSlug, projectId, teamspaceId, viewId, toolbarActions } = props;
  const { issues, issuesFilter } = useIssues(EIssuesStoreType.TEAM_PROJECT_WORK_ITEMS);
  // the workflow's team labels name the state columns
  useTeamBoardLabels(workspaceSlug, projectId, teamspaceId);
  const filterKey = getTeamspaceFilterKey(teamspaceId, viewId);
  const workItemFilters = issuesFilter?.getIssueFilters(filterKey);
  const activeLayout = workItemFilters?.displayFilters?.layout;

  useSWR(
    `PROJECT_TEAMSPACE_WORK_ITEM_FILTERS_${filterKey}`,
    () => issuesFilter?.fetchFilters(workspaceSlug, projectId, teamspaceId, viewId),
    { revalidateIfStale: false, revalidateOnFocus: false }
  );

  if (!workItemFilters) return <></>;

  return (
    <IssuesStoreContext.Provider value={EIssuesStoreType.TEAM_PROJECT_WORK_ITEMS}>
      <ProjectLevelWorkItemFiltersHOC
        entityType={EIssuesStoreType.TEAM_PROJECT_WORK_ITEMS}
        entityId={filterKey}
        filtersToShowByLayout={ISSUE_DISPLAY_FILTERS_BY_PAGE.issues.filters}
        initialWorkItemFilters={workItemFilters}
        updateFilters={issuesFilter?.updateFilterExpression.bind(issuesFilter, workspaceSlug, projectId, teamspaceId)}
        projectId={projectId}
        workspaceSlug={workspaceSlug}
      >
        {({ filter }) => (
          <div className="relative flex h-full w-full flex-col overflow-hidden">
            <TeamspaceWorkItemsToolbar
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              teamspaceId={teamspaceId}
              filterEntityId={filterKey}
              actions={toolbarActions}
            />
            {filter && <WorkItemFiltersRow filter={filter} />}
            <div className="relative h-full w-full overflow-auto bg-surface-1">
              {issues?.getIssueLoader() === "mutation" && (
                <div className="shadow-sm fixed top-[70px] right-[20px] z-50 flex h-[40px] w-[40px] items-center justify-center rounded-sm bg-layer-1">
                  <Spinner className="h-4 w-4" />
                </div>
              )}
              <TeamspaceWorkItemsLayout activeLayout={activeLayout} />
            </div>
            <IssuePeekOverview />
          </div>
        )}
      </ProjectLevelWorkItemFiltersHOC>
    </IssuesStoreContext.Provider>
  );
});
