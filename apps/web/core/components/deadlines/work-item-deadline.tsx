import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { AlertTriangle, CalendarClock, Check, ChevronDown, X } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Input } from "@plane/ui";
import { cn } from "@plane/utils";
// services
import type { TDeadlineChange, TDelayCase } from "@/services/deadline.service";
import { deadlineService } from "@/services/deadline.service";
// local
import { useAppRouter } from "@/hooks/use-app-router";
import { PersonChip } from "./person-chip";
import { DeadlineTimeline } from "./timeline";
import { STATUS_LABEL, STATUS_TONE, formatDate } from "./labels";
import { refreshApprovals, workItemDeadlineKey } from "./use-approvals";

const errorMessage = (error: unknown) =>
  (error as { error?: string } | undefined)?.error ?? "Something went wrong. Try again.";

function PendingChange(props: { workspaceSlug: string; change: TDeadlineChange; onDone: () => void }) {
  const { workspaceSlug, change, onDone } = props;
  const [comment, setComment] = useState("");
  const [saving, setSaving] = useState<string | null>(null);
  const decide = async (decision: "approve" | "reject") => {
    setSaving(decision);
    try {
      await deadlineService.decideDeadlineChange(workspaceSlug, change.id, { decision, comment });
      await refreshApprovals(workspaceSlug);
      onDone();
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: errorMessage(error) });
    } finally {
      setSaving(null);
    }
  };
  return (
    <div className="space-y-2 rounded-lg border border-warning-subtle bg-warning-subtle/40 p-3">
      <p className="text-13 text-primary">
        <span className="font-medium">{change.requested_by_name}</span> moved the due date to{" "}
        <span className="font-medium">{formatDate(change.target_date)}</span>: it waits for approval.
      </p>
      {change.can_decide && (
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder="Comment (required)"
            className="w-full flex-1 bg-surface-1"
          />
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={!comment.trim() || saving !== null}
              loading={saving === "reject"}
              onClick={() => void decide("reject")}
              prependIcon={<X className="size-3.5" />}
            >
              Reject
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={!comment.trim() || saving !== null}
              loading={saving === "approve"}
              onClick={() => void decide("approve")}
              prependIcon={<Check className="size-3.5" />}
            >
              Approve
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

/**
 * A work item's deadline: a banner when a delay case waits on the viewer, the case itself (justify or decide), and
 * the history of due date changes and approvals. Hidden while deadline approvals are off and nothing was recorded
 * that matters (an approved due date change is just the normal activity).
 */
export const WorkItemDeadlinePanel = observer(function WorkItemDeadlinePanel(props: {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
}) {
  const { workspaceSlug, projectId, issueId } = props;
  const [expanded, setExpanded] = useState(false);
  const [asking, setAsking] = useState(false);
  const router = useAppRouter();
  const { data, mutate } = useSWR(
    workspaceSlug && projectId && issueId ? workItemDeadlineKey(issueId) : null,
    () => deadlineService.workItemDeadline(workspaceSlug, projectId, issueId),
    { revalidateOnFocus: true, shouldRetryOnError: false }
  );
  if (!data) return null;
  const pending = data.changes.filter((change) => change.status === "pending");
  const hasHistory = data.cases.length > 0 || data.changes.some((change) => change.status !== "approved");
  if (!data.enabled && !hasHistory) return null;
  if (
    !data.is_overdue &&
    !data.can_request &&
    data.cases.length === 0 &&
    pending.length === 0 &&
    data.changes.length === 0
  )
    return null;

  const actionable: TDelayCase | undefined = data.cases.find((item) => item.can_submit || item.can_decide);
  const open = data.cases.find((item) => item.is_open);
  const decisions = data.cases.flatMap((item) => item.decisions ?? []);
  const openCase = (caseId: string) => router.push(`/${workspaceSlug}/approvals?case=${caseId}`);

  const askForNewDate = async () => {
    setAsking(true);
    try {
      const { case_id: caseId } = await deadlineService.requestNewDate(workspaceSlug, projectId, issueId);
      await refreshApprovals(workspaceSlug);
      openCase(caseId);
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Couldn't ask", message: errorMessage(error) });
    } finally {
      setAsking(false);
    }
  };

  return (
    <div className="space-y-3">
      {/* overdue and theirs, no case yet: ask for a new date now */}
      {data.can_request && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-danger-strong bg-danger-subtle px-3 py-2.5">
          <span className="flex items-start gap-2 text-13 text-danger-primary">
            <AlertTriangle className="mt-0.5 size-4 flex-shrink-0" />
            <span>
              <span className="font-medium">Overdue.</span> Past its approved deadline (
              {formatDate(data.approved_deadline)}).
            </span>
          </span>
          <Button
            variant="primary"
            size="sm"
            loading={asking}
            onClick={() => void askForNewDate()}
            prependIcon={<CalendarClock className="size-3.5" />}
          >
            Ask for a new date
          </Button>
        </div>
      )}
      {/* overdue, for everyone else: where its approval happens */}
      {data.enabled && data.is_overdue && !data.can_request && !actionable && !open && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-danger-strong bg-danger-subtle px-3 py-2.5">
          <span className="flex items-start gap-2 text-13 text-danger-primary">
            <AlertTriangle className="mt-0.5 size-4 flex-shrink-0" />
            <span>
              <span className="font-medium">Overdue.</span> Past its approved deadline (
              {formatDate(data.approved_deadline)}). Its assignee asks for a new date in Approvals.
            </span>
          </span>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => router.push(`/${workspaceSlug}/approvals`)}
            prependIcon={<CalendarClock className="size-3.5" />}
          >
            Open Approvals
          </Button>
        </div>
      )}
      {actionable?.can_submit && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-danger-strong bg-danger-subtle px-3 py-2.5">
          <span className="flex items-start gap-2 text-13 text-danger-primary">
            <AlertTriangle className="mt-0.5 size-4 flex-shrink-0" />
            <span>
              <span className="font-medium">Overdue: justify the delay.</span> Missed{" "}
              {formatDate(actionable.missed_date)}
              {actionable.return_count > 0 ? " · sent back to you" : ""}
            </span>
          </span>
          <Button
            variant="primary"
            size="sm"
            onClick={() => openCase(actionable.id)}
            prependIcon={<CalendarClock className="size-3.5" />}
          >
            Justify &amp; ask for a new date
          </Button>
        </div>
      )}
      {actionable?.can_decide && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-warning-subtle bg-warning-subtle px-3 py-2.5">
          <span className="flex items-center gap-2 text-13 text-warning-primary">
            <CalendarClock className="size-4 flex-shrink-0" />
            <span className="font-medium">A delay justification waits for your approval.</span>
          </span>
          <Button variant="primary" size="sm" onClick={() => openCase(actionable.id)}>
            Review
          </Button>
        </div>
      )}
      {open && !actionable && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-subtle px-3 py-2">
          <span className="text-12 text-tertiary">Delay case:</span>
          <span className={cn("rounded-sm px-2 py-0.5 text-11 font-medium", STATUS_TONE[open.status])}>
            {STATUS_LABEL[open.status]}
          </span>
          {(open.step === "developer" ? (open.developer_id ? [open.developer_id] : []) : open.current_approver_ids).map(
            (id) => (
              <PersonChip key={id} memberId={id} subtitle={open.step_label || undefined} />
            )
          )}
          <button
            type="button"
            onClick={() => openCase(open.id)}
            className="ml-auto text-12 text-accent-primary hover:underline"
          >
            Open
          </button>
        </div>
      )}
      {pending.map((change) => (
        <PendingChange key={change.id} workspaceSlug={workspaceSlug} change={change} onDone={() => void mutate()} />
      ))}
      <div className="rounded-lg border border-subtle">
        <button
          type="button"
          onClick={() => setExpanded((value) => !value)}
          className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left"
          aria-expanded={expanded}
        >
          <span className="flex min-w-0 items-start gap-2">
            <CalendarClock className="mt-0.5 size-4 flex-shrink-0 text-tertiary" />
            <span className="min-w-0">
              <span className="block text-13 font-medium text-primary">Deadline & approvals</span>
              <span className="block text-12 text-tertiary">
                Approved deadline {formatDate(data.approved_deadline)}
              </span>
            </span>
          </span>
          <span className="flex flex-shrink-0 items-center gap-2">
            <ChevronDown className={cn("size-4 text-tertiary transition-transform", { "rotate-180": expanded })} />
          </span>
        </button>
        {expanded && (
          <div className="border-t border-subtle px-3 py-3">
            <DeadlineTimeline decisions={decisions} changes={data.changes} />
          </div>
        )}
      </div>
    </div>
  );
});
