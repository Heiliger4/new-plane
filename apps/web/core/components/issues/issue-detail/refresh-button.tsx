import { observer } from "mobx-react";
import { useSWRConfig } from "swr";
// components
import { RefreshButton } from "@/components/common/refresh-button";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
};

/** Reloads this work item only (properties, sub-work items, relations, activity and its cards), not the rest of the page. */
export const WorkItemRefreshButton = observer(function WorkItemRefreshButton(props: Props) {
  const { workspaceSlug, projectId, issueId } = props;
  const { mutate } = useSWRConfig();
  const { fetchIssue, fetchRelations } = useIssueDetail();

  return (
    <RefreshButton
      onRefresh={() =>
        Promise.allSettled([
          // the work item with its sub-work items, activity and comments
          fetchIssue(workspaceSlug, projectId, issueId),
          fetchRelations(workspaceSlug, projectId, issueId),
          // its cards (workflow, defects, deadline, time tracking, testing): only the ones keyed by this work item
          mutate((key) => (typeof key === "string" ? key : JSON.stringify(key ?? "")).includes(issueId)),
        ])
      }
    />
  );
});
