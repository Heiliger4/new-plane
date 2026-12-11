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

/** Reloads this work item's section (properties, sub-work items, relations, activity, defects, deadline) in place. */
export const WorkItemRefreshButton = observer(function WorkItemRefreshButton(props: Props) {
  const { workspaceSlug, projectId, issueId } = props;
  const [refreshing, setRefreshing] = useState(false);
  const { isMobile } = usePlatformOS();
  const { mutate } = useSWRConfig();
  const { fetchIssue, fetchSubIssues, fetchRelations, fetchActivities, fetchComments } = useIssueDetail();

  const refresh = async () => {
    if (refreshing) return;
    setRefreshing(true);
    try {
      await Promise.allSettled([
        fetchIssue(workspaceSlug, projectId, issueId),
        fetchSubIssues(workspaceSlug, projectId, issueId),
        fetchRelations(workspaceSlug, projectId, issueId),
        fetchActivities(workspaceSlug, projectId, issueId),
        fetchComments(workspaceSlug, projectId, issueId),
        // the page's other cards (workflow, defects, deadline) load through SWR: revalidate what is on screen
        mutate(() => true),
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
