import React, { useEffect, useRef } from "react";
import { toJS } from "mobx";
import { observer } from "mobx-react";
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { ISSUE_DISPLAY_FILTERS_BY_PAGE, STATE_GROUPS } from "@plane/constants";
import type { IWorkItemFilterInstance } from "@plane/shared-state";
import type { TWorkItemFilterExpression } from "@plane/types";
import { EIssuesStoreType } from "@plane/types";
// components
import { ProfileIssuesKanBanLayout } from "@/components/issues/issue-layouts/kanban/roots/profile-issues-root";
import { ProfileIssuesListLayout } from "@/components/issues/issue-layouts/list/roots/profile-issues-root";
import { IssuePeekOverview } from "@/components/issues/peek-overview";
import { WorkspaceLevelWorkItemFiltersHOC } from "@/components/work-item-filters/filters-hoc/workspace-level";
import { WorkItemFiltersRow } from "@/components/work-item-filters/filters-row";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { IssuesStoreContext } from "@/hooks/use-issue-layout-store";

type Props = {
  type: "assigned" | "subscribed" | "created";
};

/**
 * A link from the profile's workload (`?state_group=started`) opens the list filtered to that state group, shown in the
 * filter row like any filter. It only lasts while that list is open: leaving it (another tab, or another page) puts
 * back the filters the person had before, so it never follows them to Created or Subscribed or a later visit.
 */
function FilterFromLink(props: {
  filter: IWorkItemFilterInstance;
  ownFilters: TWorkItemFilterExpression | undefined;
  restoreAfterLeaving: (filters: TWorkItemFilterExpression) => void;
}) {
  const { filter, ownFilters, restoreAfterLeaving } = props;
  const stateGroup = useSearchParams().get("state_group");
  const pathname = usePathname();
  const router = useRouter();
  // the page the link opened and the person's own filters from before it
  const applied = useRef<{ path: string; ownFilters: TWorkItemFilterExpression } | null>(null);
  const restoreRef = useRef(restoreAfterLeaving);
  restoreRef.current = restoreAfterLeaving;

  useEffect(() => {
    if (!stateGroup || !(stateGroup in STATE_GROUPS)) return;
    if (!applied.current) applied.current = { path: pathname, ownFilters: toJS(ownFilters) ?? {} };
    filter.resetExpression({ state_group__in: stateGroup });
    router.replace(pathname);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter, stateGroup]);

  // switching to another tab keeps this page: put the own filters back through the filter row
  useEffect(() => {
    if (applied.current && pathname !== applied.current.path) {
      filter.resetExpression(applied.current.ownFilters);
      applied.current = null;
    }
  }, [filter, pathname]);

  // leaving the profile altogether: the filter row goes too, so the store gets them back directly
  useEffect(
    () => () => {
      if (applied.current) restoreRef.current(applied.current.ownFilters);
    },
    []
  );
  return null;
}

export const ProfileIssuesPage = observer(function ProfileIssuesPage(props: Props) {
  const { type } = props;
  const { workspaceSlug, userId } = useParams();
  // store hooks
  const {
    issues: { setViewId },
    issuesFilter: { issueFilters, fetchFilters, updateFilterExpression },
  } = useIssues(EIssuesStoreType.PROFILE);
  // derived values
  const activeLayout = issueFilters?.displayFilters?.layout || undefined;

  useEffect(() => {
    if (setViewId) setViewId(type);
  }, [type, setViewId]);

  useSWR(
    workspaceSlug && userId ? `CURRENT_WORKSPACE_PROFILE_ISSUES_${workspaceSlug}_${userId}` : null,
    async () => {
      if (workspaceSlug && userId) {
        await fetchFilters(workspaceSlug, userId);
      }
    },
    { revalidateIfStale: false, revalidateOnFocus: false }
  );

  return (
    <IssuesStoreContext.Provider value={EIssuesStoreType.PROFILE}>
      <WorkspaceLevelWorkItemFiltersHOC
        entityId={userId}
        entityType={EIssuesStoreType.PROFILE}
        filtersToShowByLayout={ISSUE_DISPLAY_FILTERS_BY_PAGE.profile_issues.filters}
        initialWorkItemFilters={issueFilters}
        updateFilters={updateFilterExpression.bind(updateFilterExpression, workspaceSlug, userId)}
        workspaceSlug={workspaceSlug}
      >
        {({ filter: profileWorkItemsFilter }) => (
          <>
            <div className="flex h-full w-full flex-col">
              {profileWorkItemsFilter && (
                <FilterFromLink
                  filter={profileWorkItemsFilter}
                  ownFilters={issueFilters?.richFilters}
                  restoreAfterLeaving={(filters) => void updateFilterExpression(workspaceSlug, userId, filters)}
                />
              )}
              {profileWorkItemsFilter && <WorkItemFiltersRow filter={profileWorkItemsFilter} />}
              <div className="relative h-full w-full overflow-auto">
                {activeLayout === "list" ? (
                  <ProfileIssuesListLayout />
                ) : activeLayout === "kanban" ? (
                  <ProfileIssuesKanBanLayout />
                ) : null}
              </div>
            </div>
            {/* peek overview */}
            <IssuePeekOverview />
          </>
        )}
      </WorkspaceLevelWorkItemFiltersHOC>
    </IssuesStoreContext.Provider>
  );
});
