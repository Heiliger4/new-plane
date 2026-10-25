import { useCallback } from "react";
import { observer } from "mobx-react";
import { SlidersHorizontal } from "lucide-react";
// plane imports
import { EIssueFilterType, ISSUE_DISPLAY_FILTERS_BY_PAGE } from "@plane/constants";
import type { IIssueDisplayFilterOptions, IIssueDisplayProperties } from "@plane/types";
import { EIssueLayoutTypes, EIssuesStoreType } from "@plane/types";
// components
import { DisplayFiltersSelection, FiltersDropdown, LayoutSelection } from "@/components/issues/issue-layouts/filters";
import { WorkItemFiltersToggle } from "@/components/work-item-filters/filters-toggle";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";

const LAYOUTS = [
  EIssueLayoutTypes.LIST,
  EIssueLayoutTypes.KANBAN,
  EIssueLayoutTypes.CALENDAR,
  EIssueLayoutTypes.SPREADSHEET,
  EIssueLayoutTypes.GANTT,
];

type Props = {
  workspaceSlug: string;
  projectId: string;
  teamspaceId: string;
  /** rich filter store entity: the teamspace, or the open saved view */
  filterEntityId: string;
  actions?: React.ReactNode;
};

export const TeamspaceWorkItemsToolbar = observer(function TeamspaceWorkItemsToolbar(props: Props) {
  const { workspaceSlug, projectId, teamspaceId, filterEntityId, actions } = props;
  const {
    issuesFilter: { issueFilters, updateFilters },
  } = useIssues(EIssuesStoreType.TEAM_PROJECT_WORK_ITEMS);
  const { getProjectById } = useProject();
  const project = getProjectById(projectId);
  const activeLayout = issueFilters?.displayFilters?.layout;

  const update = useCallback(
    (type: typeof EIssueFilterType.DISPLAY_FILTERS | typeof EIssueFilterType.DISPLAY_PROPERTIES, value: object) =>
      void updateFilters(workspaceSlug, projectId, type, value, teamspaceId),
    [updateFilters, workspaceSlug, projectId, teamspaceId]
  );

  return (
    <div className="flex flex-wrap items-center justify-end gap-2 border-b border-subtle px-page-x py-2">
      {actions}
      <LayoutSelection
        layouts={LAYOUTS}
        onChange={(layout) => update(EIssueFilterType.DISPLAY_FILTERS, { layout })}
        selectedLayout={activeLayout}
      />
      <WorkItemFiltersToggle entityType={EIssuesStoreType.TEAM_PROJECT_WORK_ITEMS} entityId={filterEntityId} />
      <FiltersDropdown miniIcon={<SlidersHorizontal className="size-3.5" />} title="Display" placement="bottom-end">
        <DisplayFiltersSelection
          layoutDisplayFiltersOptions={
            activeLayout ? ISSUE_DISPLAY_FILTERS_BY_PAGE.issues.layoutOptions[activeLayout] : undefined
          }
          displayFilters={issueFilters?.displayFilters ?? {}}
          handleDisplayFiltersUpdate={(value: Partial<IIssueDisplayFilterOptions>) =>
            update(EIssueFilterType.DISPLAY_FILTERS, value)
          }
          displayProperties={issueFilters?.displayProperties ?? {}}
          handleDisplayPropertiesUpdate={(value: Partial<IIssueDisplayProperties>) =>
            update(EIssueFilterType.DISPLAY_PROPERTIES, value)
          }
          cycleViewDisabled={!project?.cycle_view}
          moduleViewDisabled={!project?.module_view}
        />
      </FiltersDropdown>
    </div>
  );
});
