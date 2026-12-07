import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ClipboardCheck, Send } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaRequest } from "@plane/types";
import { cn, renderFormattedDate } from "@plane/utils";
// hooks
import { useProject } from "@/hooks/store/use-project";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { inputClass, qaToastError, qaToastSuccess } from "./helpers";
import { QaSelect } from "./select";
import { useQaMembers } from "./use-qa";

const STATUS_TEXT: Record<TQaRequest["status"], string> = {
  pending: "Waiting for QA",
  accepted: "Accepted",
  declined: "Declined",
  done: "Tested",
};
const OUTCOME_CLASS: Record<string, string> = {
  passed: "text-success-primary",
  failed: "text-danger-primary",
  blocked: "text-warning-primary",
};

/**
 * On a work item's page: send it to a tracker (QA, Security ...) to be tested, and see where each request stands.
 * Only in projects with the Issue tracker on.
 */
export const WorkItemQaCard = observer(function WorkItemQaCard(props: {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  disabled?: boolean;
}) {
  const { workspaceSlug, projectId, issueId, disabled } = props;
  const { getProjectById } = useProject();
  const enabled = !!getProjectById(projectId)?.qa_view;
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const { data: requests, mutate } = useSWR(enabled ? `QA_ISSUE_REQUESTS_${issueId}` : null, () =>
    qaService.listRequests(workspaceSlug, projectId, { issue: issueId })
  );
  const { data: trackers } = useSWR(enabled ? `QA_INTAKE_TRACKERS_${projectId}` : null, () =>
    qaService.intakeTrackers(workspaceSlug, projectId)
  );
  const [sending, setSending] = useState(false);
  const [trackerId, setTrackerId] = useState("");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  if (!enabled || !trackers?.length) return null;
  // a tracker it is already with can't take it again
  const busy = new Set(
    (requests ?? []).filter((r) => r.status === "pending" || r.status === "accepted").map((r) => r.tracker.id)
  );
  const free = trackers.filter((t) => !busy.has(t.id));

  const send = async () => {
    const target = trackerId || free[0]?.id;
    if (!target) return;
    setSaving(true);
    try {
      const made = await qaService.sendToQa(workspaceSlug, projectId, { issue_id: issueId, tracker_id: target, note });
      await mutate();
      setSending(false);
      setNote("");
      qaToastSuccess(`Sent to ${made.tracker.name}`);
    } catch (error) {
      qaToastError(error, "Not sent");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mt-4 rounded-lg border border-subtle p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-13 font-medium text-primary">
          <ClipboardCheck className="h-4 w-4 text-tertiary" />
          Testing
        </span>
        {!disabled && !sending && free.length > 0 && (
          <Button
            size="sm"
            variant="secondary"
            prependIcon={<Send className="h-3 w-3" />}
            onClick={() => setSending(true)}
          >
            Send to QA
          </Button>
        )}
      </div>
      {sending && (
        <div className="mt-3 flex flex-col gap-2">
          {free.length > 1 && (
            <QaSelect
              ariaLabel="Tracker"
              value={trackerId || free[0].id}
              onChange={setTrackerId}
              options={free.map((t) => ({ value: t.id, label: t.name, color: t.color }))}
            />
          )}
          <textarea
            className={inputClass}
            rows={2}
            placeholder="What to test, where it is deployed (optional)"
            aria-label="Note"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button size="sm" variant="secondary" onClick={() => setSending(false)}>
              Cancel
            </Button>
            <Button size="sm" variant="primary" loading={saving} onClick={() => void send()}>
              Send to {free.find((t) => t.id === (trackerId || free[0].id))?.name}
            </Button>
          </div>
        </div>
      )}
      {!!requests?.length && (
        <ul className="mt-3 flex flex-col gap-2">
          {requests.map((r) => (
            <li key={r.id} className="rounded-md bg-layer-1 px-2.5 py-2 text-12">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 font-medium text-primary">
                  <span className="h-2 w-2 rounded-full" style={{ backgroundColor: r.tracker.color }} />
                  {r.tracker.name}
                </span>
                <span className={cn("font-medium", r.outcome ? OUTCOME_CLASS[r.outcome] : "text-secondary")}>
                  {r.status === "done" ? `Tested · ${r.outcome}` : STATUS_TEXT[r.status]}
                </span>
              </div>
              <div className="mt-0.5 text-tertiary">
                {r.status === "accepted" &&
                  `${r.module?.name ?? ""}${r.assigned_qa_id ? ` · ${nameOf(r.assigned_qa_id)}` : ""}${
                    r.due_date ? ` · due ${renderFormattedDate(r.due_date)}` : ""
                  }`}
                {r.status === "pending" && `Sent ${renderFormattedDate(r.created_at)}`}
                {(r.outcome_note || r.decision_note) && r.status !== "pending" && (
                  <span className="block text-secondary">{r.outcome_note || r.decision_note}</span>
                )}
              </div>
              <Link
                href={`/${workspaceSlug}/projects/${projectId}/qa/intake`}
                className="mt-1 inline-block text-11 text-accent-primary hover:underline"
              >
                Open intake
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
});
