import { useState } from "react";
import { observer } from "mobx-react";
import { useSWRConfig } from "swr";
import { RefreshCw } from "lucide-react";
// plane imports
import { IconButton } from "@plane/propel/icon-button";
import { Tooltip } from "@plane/propel/tooltip";
import { cn } from "@plane/utils";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { usePlatformOS } from "@/hooks/use-platform-os";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
};

/** Reloads this work item only (properties, sub-work items, relations, activity and its cards), not the rest of the page. */
export const WorkItemRefreshButton = observer(function WorkItemRefreshButton(props: Props) {
  const { workspaceSlug, projectId, issueId } = props;
  const [refreshing, setRefreshing] = useState(false);
  const { isMobile } = usePlatformOS();
  const { mutate } = useSWRConfig();
  const { fetchIssue, fetchRelations } = useIssueDetail();

  const refresh = async () => {
    if (refreshing) return;
    setRefreshing(true);
    try {
      await Promise.allSettled([
        // the work item with its sub-work items, activity and comments
        fetchIssue(workspaceSlug, projectId, issueId),
        fetchRelations(workspaceSlug, projectId, issueId),
        // its cards (workflow, defects, deadline, time tracking, testing): only the ones keyed by this work item
        mutate((key) => (typeof key === "string" ? key : JSON.stringify(key ?? "")).includes(issueId)),
      ]);
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <Tooltip tooltipContent="Refresh" isMobile={isMobile}>
      <IconButton
        variant="secondary"
        size="lg"
        aria-label="Refresh"
        disabled={refreshing}
        onClick={() => void refresh()}
        icon={RefreshCw}
        className={cn({ "[&_svg]:animate-spin": refreshing })}
      />
    </Tooltip>
  );
});
