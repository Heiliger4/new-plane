import type { TIssue } from "@plane/types";

/**
 * A work item's own sub-work items as "done out of total" (the rows' "4/5"), the way its detail page counts them:
 * cancelled ones count as neither. Undefined when the list didn't send the counts, or there is nothing to count.
 */
export const getSubIssueProgress = (issue: TIssue | undefined) => {
  const done = issue?.sub_issues_done_count;
  const open = issue?.sub_issues_open_count;
  if (done === undefined || open === undefined || done + open === 0) return undefined;
  return { done, open, total: done + open, percentage: (done / (done + open)) * 100 };
};
