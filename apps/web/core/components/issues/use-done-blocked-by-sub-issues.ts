import type { TIssue, TStateGroups } from "@plane/types";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";

export type TBlockedStateGroups = { groups: TStateGroups[]; reason: string };

/**
 * Done states are greyed out in a work item's state dropdown while its sub-work items are still open (cancelled ones
 * don't count): nothing says Done while work under it is open. The server enforces it too, at every level.
 * Uses the list's count, or the sub-work items the detail page loaded. Use it inside an observer.
 */
export const useDoneBlockedBySubIssues = (issue: TIssue | undefined): TBlockedStateGroups | undefined => {
  const {
    subIssues: { stateDistributionByIssueId },
  } = useIssueDetail();
  if (!issue) return undefined;
  const distribution = stateDistributionByIssueId(issue.id);
  const open = distribution
    ? Object.entries(distribution)
        .filter(([group]) => group !== "completed" && group !== "cancelled")
        .reduce((sum, [, ids]) => sum + (ids?.length ?? 0), 0)
    : (issue.sub_issues_open_count ?? 0);
  if (open === 0) return undefined;
  return { groups: ["completed"], reason: `${open} sub-work item${open === 1 ? "" : "s"} open` };
};
