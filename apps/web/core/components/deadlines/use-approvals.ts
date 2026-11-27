import useSWR, { mutate as globalMutate } from "swr";
// services
import { deadlineService } from "@/services/deadline.service";

export const approvalsSummaryKey = (workspaceSlug: string) => `APPROVALS_SUMMARY_${workspaceSlug}`;
export const workItemDeadlineKey = (issueId: string) => `WORK_ITEM_DEADLINE_${issueId}`;

/** After a decision: the sidebar badge, the open lists and the work item panels read again. */
export const refreshApprovals = (workspaceSlug: string) =>
  globalMutate(
    (key) =>
      typeof key === "string" &&
      (key === approvalsSummaryKey(workspaceSlug) ||
        key.startsWith(`APPROVALS_LIST_${workspaceSlug}`) ||
        key.startsWith("WORK_ITEM_DEADLINE_") ||
        key.startsWith(`DELAY_CASE_${workspaceSlug}`))
  );

/** Whether Approvals shows in the sidebar, and its counts (refreshed on focus and every few minutes). */
export const useApprovalsSummary = (workspaceSlug: string | undefined) =>
  useSWR(
    workspaceSlug ? approvalsSummaryKey(workspaceSlug) : null,
    workspaceSlug ? () => deadlineService.summary(workspaceSlug) : null,
    { revalidateOnFocus: true, refreshInterval: 5 * 60_000, shouldRetryOnError: false }
  );
