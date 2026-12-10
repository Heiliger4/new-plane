import { observer } from "mobx-react";
import useSWR from "swr";
import { Undo2 } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EIssuesStoreType } from "@plane/types";
// components
import { IssueDetailWidgetButton } from "@/components/issues/issue-detail-widgets/widget-button";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
// services
import { deadlineService } from "@/services/deadline.service";
// local
import { workItemDeadlineKey } from "./use-approvals";

/**
 * Sends the work item back to the state its last hand-over came from (shown to those who may): the move opens the
 * Send back window for who and by when.
 */
export const SendBackActionButton = observer(function SendBackActionButton(props: {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
}) {
  const { workspaceSlug, projectId, issueId } = props;
  const { issues: projectIssues } = useIssues(EIssuesStoreType.PROJECT);
  const { data, mutate } = useSWR(
    workspaceSlug && projectId && issueId ? workItemDeadlineKey(issueId) : null,
    () => deadlineService.workItemDeadline(workspaceSlug, projectId, issueId),
    { revalidateOnFocus: true, shouldRetryOnError: false }
  );
  const target = data?.send_back_to;
  if (!target) return null;

  const sendBack = () =>
    void projectIssues
      .updateIssue(workspaceSlug, projectId, issueId, { state_id: target.id })
      .then(() => mutate())
      .catch((error: unknown) =>
        setToast({
          type: TOAST_TYPE.ERROR,
          title: "Not sent back",
          message: (error as { error?: string } | undefined)?.error ?? "Something went wrong. Try again.",
        })
      );

  return (
    <button
      type="button"
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        sendBack();
      }}
    >
      <IssueDetailWidgetButton
        title="Send back"
        icon={<Undo2 className="h-3.5 w-3.5 flex-shrink-0" strokeWidth={2} />}
      />
    </button>
  );
});
