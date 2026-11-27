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

/** Approvals the person has already seen (in this browser): their counts disappear until something new arrives */
const seenStorageKey = (workspaceSlug: string) => `approvals_seen_${workspaceSlug}`;

const readSeen = (workspaceSlug: string): string[] => {
  try {
    const raw = window.localStorage.getItem(seenStorageKey(workspaceSlug));
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === "string") : [];
  } catch {
    return [];
  }
};

export const useSeenApprovals = (workspaceSlug: string | undefined) => {
  const key = workspaceSlug ? `APPROVALS_SEEN_${workspaceSlug}` : null;
  const { data: seen = [], mutate } = useSWR(key, () => (workspaceSlug ? readSeen(workspaceSlug) : []), {
    revalidateOnFocus: true,
  });
  const seenSet = new Set(seen);
  return {
    unseen: (ids: string[] | undefined) => (ids ?? []).filter((id) => !seenSet.has(id)).length,
    markSeen: (ids: string[]) => {
      if (!workspaceSlug || ids.every((id) => seenSet.has(id))) return;
      // keep the list short: only the most recent ids matter
      const next = Array.from(new Set([...seen, ...ids])).slice(-500);
      try {
        window.localStorage.setItem(seenStorageKey(workspaceSlug), JSON.stringify(next));
      } catch {
        // private windows can refuse storage: the counts just stay
      }
      void mutate(next, { revalidate: false });
    },
  };
};
