import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { CalendarClock, CheckCircle2, ExternalLink, Forward, Send, XCircle } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EModalPosition, EModalWidth, Loader, ModalCore, TextArea } from "@plane/ui";
import { cn, renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";

// services
import type { TDelayCase, TDelayCategoryOption } from "@/services/deadline.service";
import { deadlineService } from "@/services/deadline.service";
// local
import { CaseStatusBadge } from "./status-badge";
import { DeadlineTimeline } from "./timeline";
import { ACTING_AS_LABEL, caseTitle, formatDate, formatDateTime } from "./labels";
import { refreshApprovals } from "./use-approvals";

/** The earliest due date anyone may set: tomorrow. */
const tomorrowDate = () => {
  const date = new Date();
  date.setHours(0, 0, 0, 0);
  date.setDate(date.getDate() + 1);
  return date;
};

const errorMessage = (error: unknown) =>
  (error as { error?: string } | undefined)?.error ?? "Something went wrong. Try again.";

/** The developer's justification form (also after the case was sent back). */
function JustifyForm(props: {
  workspaceSlug: string;
  delayCase: TDelayCase;
  categories: TDelayCategoryOption[];
  onDone: (next: TDelayCase) => void;
}) {
  const { workspaceSlug, delayCase, categories, onDone } = props;
  const [justification, setJustification] = useState(delayCase.justification ?? "");
  const [category, setCategory] = useState(delayCase.category || "");
  const [requestedDate, setRequestedDate] = useState(delayCase.requested_date ?? "");
  // the sentence a reason chip put in the box: picking another chip replaces it, typed text is never replaced
  const [chipText, setChipText] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const pickCategory = (option: TDelayCategoryOption) => {
    setCategory(option.key);
    const sentence = `${option.label}: `;
    if (!justification.trim() || justification === chipText) {
      setJustification(sentence);
      setChipText(sentence);
    }
  };

  const submit = async () => {
    if (!requestedDate) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not sent", message: "Propose the new due date." });
      return;
    }
    setSaving(true);
    try {
      const next = await deadlineService.submit(workspaceSlug, delayCase.id, {
        justification,
        // no chip picked: "Other"
        category: category || "other",
        requested_date: requestedDate || null,
      });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Sent", message: "Your justification went to the next approver." });
      await refreshApprovals(workspaceSlug);
      onDone(next);
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not sent", message: errorMessage(error) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-2 rounded-lg border border-danger-subtle bg-danger-subtle/40 p-3">
      <p className="text-13 font-medium text-primary">
        {delayCase.status === "rejected"
          ? "It was rejected: you can resubmit it"
          : delayCase.return_count > 0
            ? "It was sent back: improve your justification"
            : "Why was the deadline missed?"}
      </p>
      <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Reason category">
        {categories.map((option) => (
          <button
            key={option.key}
            type="button"
            role="radio"
            aria-checked={category === option.key}
            onClick={() => pickCategory(option)}
            className={cn("rounded-md border px-2 py-1 text-12", {
              "border-accent-strong bg-accent-subtle text-accent-primary": category === option.key,
              "border-subtle bg-surface-1 text-secondary hover:bg-layer-1": category !== option.key,
            })}
          >
            {option.label}
          </button>
        ))}
      </div>
      <TextArea
        value={justification}
        onChange={(event) => setJustification(event.target.value)}
        placeholder="What happened, and what you're doing about it"
        className="min-h-24 w-full resize-y bg-surface-1"
        maxLength={5000}
      />
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1 text-12 text-secondary">
          Proposed new due date
          <span className="text-11 text-tertiary">Your team lead, director or CTO may change it</span>
          <DateDropdown
            value={requestedDate || null}
            onChange={(next) => setRequestedDate(next ? (renderFormattedPayloadDate(next) ?? "") : "")}
            minDate={tomorrowDate()}
            buttonVariant="border-with-text"
            buttonClassName="w-44 bg-surface-1"
            placeholder="Pick a date"
            closeOnSelect
          />
        </div>
        <Button
          variant="primary"
          size="sm"
          loading={saving}
          disabled={!justification.trim()}
          onClick={() => void submit()}
          prependIcon={<Send className="size-3.5" />}
        >
          {delayCase.status === "rejected" ? "Resubmit" : "Send for approval"}
        </Button>
      </div>
    </div>
  );
}

/** Ready-made decision comments: a click puts one in the comment box. */
const DECISION_MESSAGES = [
  "Valid reason, approved.",
  "Approved; keep the new date.",
  "Needs more detail.",
  "Not a valid reason.",
];

/**
 * Approve (keeping the proposed due date or setting another), send back, reject, or (a director) send it to the CTO,
 * with a required comment.
 */
function DecideForm(props: { workspaceSlug: string; delayCase: TDelayCase; onDone: (next: TDelayCase) => void }) {
  const { workspaceSlug, delayCase, onDone } = props;
  const [comment, setComment] = useState("");
  // the message a chip put in the box: picking another chip replaces it, typed text is never replaced
  const [chipText, setChipText] = useState<string | null>(null);
  const [date, setDate] = useState(delayCase.requested_date ?? "");
  const [saving, setSaving] = useState<string | null>(null);
  const changedDate = !!date && date !== delayCase.requested_date;

  const decide = async (decision: "approve" | "return" | "reject" | "forward") => {
    setSaving(decision);
    try {
      const next = await deadlineService.decide(workspaceSlug, delayCase.id, {
        decision,
        comment,
        date: decision === "approve" || decision === "forward" ? date || null : null,
      });
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: {
          approve: delayCase.approve_is_final ? "Approved: due date set" : "Approved",
          return: "Sent back",
          reject: "Rejected",
          forward: "Sent to the CTO",
        }[decision],
        message: "Recorded with your comment.",
      });
      setComment("");
      await refreshApprovals(workspaceSlug);
      onDone(next);
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: errorMessage(error) });
    } finally {
      setSaving(null);
    }
  };

  return (
    <div className="space-y-3 rounded-lg border border-accent-subtle bg-accent-subtle/40 p-3">
      <p className="text-13 font-medium text-primary">
        Your decision
        {delayCase.acting_as && (
          <span className="font-normal ml-1 text-tertiary">
            as {delayCase.acting_as_label ?? ACTING_AS_LABEL[delayCase.acting_as] ?? delayCase.acting_as}
          </span>
        )}
      </p>
      <div className="flex flex-wrap items-center gap-2 text-12 text-secondary">
        Due date
        <DateDropdown
          value={date || null}
          onChange={(next) => setDate(next ? (renderFormattedPayloadDate(next) ?? "") : "")}
          minDate={tomorrowDate()}
          buttonVariant="border-with-text"
          buttonClassName="w-44 bg-surface-1"
          placeholder="Pick a date"
          closeOnSelect
        />
        <span className="text-11 text-tertiary">
          {changedDate
            ? "Your date replaces the proposed one"
            : delayCase.requested_date
              ? `Proposed: ${formatDate(delayCase.requested_date)}; keep it or set yours`
              : "Set the due date"}
        </span>
      </div>
      <div className="flex flex-wrap gap-1.5" aria-label="Ready-made comments">
        {DECISION_MESSAGES.map((message) => (
          <button
            key={message}
            type="button"
            aria-pressed={comment === message}
            onClick={() => {
              if (!comment.trim() || comment === chipText) {
                setComment(message);
                setChipText(message);
              }
            }}
            className={cn("rounded-md border px-2 py-1 text-12", {
              "border-accent-strong bg-accent-subtle text-accent-primary": comment === message,
              "border-subtle bg-surface-1 text-secondary hover:bg-layer-1": comment !== message,
            })}
          >
            {message}
          </button>
        ))}
      </div>
      <TextArea
        value={comment}
        onChange={(event) => setComment(event.target.value)}
        placeholder="Your comment (required)"
        className="min-h-20 w-full resize-y bg-surface-1"
        maxLength={2000}
      />
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button
          variant="secondary"
          size="sm"
          loading={saving === "reject"}
          disabled={!comment.trim() || saving !== null}
          onClick={() => void decide("reject")}
          prependIcon={<XCircle className="size-3.5" />}
        >
          Reject
        </Button>

        {delayCase.can_forward && (
          <Button
            variant="secondary"
            size="sm"
            loading={saving === "forward"}
            disabled={!comment.trim() || !date || saving !== null}
            onClick={() => void decide("forward")}
            prependIcon={<Forward className="size-3.5" />}
          >
            Send to the CTO
          </Button>
        )}
        <Button
          variant="primary"
          size="sm"
          loading={saving === "approve"}
          disabled={!comment.trim() || !date || saving !== null}
          onClick={() => void decide("approve")}
          prependIcon={<CheckCircle2 className="size-3.5" />}
        >
          {delayCase.approve_is_final ? "Approve & set the date" : "Approve"}
        </Button>
      </div>
      <p className="text-11 text-tertiary">
        {delayCase.approve_is_final
          ? "Approving sets the work item's due date; people below your rank can't change it."
          : "Approving sends it to the next approver with this date."}{" "}
        Rejecting sends it back to the developer, who can fix it and resubmit.
      </p>
    </div>
  );
}

/** A case's details, its full history and what the viewer may do now. Used by the Approvals page and work items. */
export const DelayCaseDetails = observer(function DelayCaseDetails(props: {
  workspaceSlug: string;
  delayCase: TDelayCase;
  categories: TDelayCategoryOption[];
  onChanged?: (next: TDelayCase) => void;
  showWorkItemLink?: boolean;
}) {
  const { workspaceSlug, delayCase, categories, onChanged, showWorkItemLink = true } = props;
  const workItemHref =
    delayCase.issue_id && delayCase.project_id
      ? `/${workspaceSlug}/projects/${delayCase.project_id}/issues/${delayCase.issue_id}`
      : null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-12 text-tertiary">{delayCase.developer_name} missed the deadline</p>
          <p className="text-15 truncate font-medium text-primary">{caseTitle(delayCase)}</p>
        </div>
        <CaseStatusBadge delayCase={delayCase} />
      </div>
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {[
          { label: "Approved deadline", value: formatDate(delayCase.missed_date) },
          { label: "Days late", value: String(delayCase.days_late) },
          { label: "Opened", value: formatDate(delayCase.created_at) },
          {
            label: delayCase.is_open ? "Step due" : "Closed",
            value: delayCase.is_open ? formatDateTime(delayCase.step_due_at) : formatDateTime(delayCase.closed_at),
          },
        ].map((item) => (
          <div key={item.label} className="rounded-md border border-subtle px-2.5 py-1.5">
            <dt className="text-11 text-tertiary">{item.label}</dt>
            <dd className="text-13 font-medium text-primary">{item.value}</dd>
          </div>
        ))}
      </dl>
      {delayCase.is_past_due && (
        <p className="flex items-center gap-1.5 text-12 text-danger-primary">
          <CalendarClock className="size-3.5" /> This step is past its time limit: the next level up was told, and it
          still waits for a decision here.
        </p>
      )}
      {delayCase.justification && (
        <div className="rounded-lg border border-subtle p-3">
          <p className="text-11 text-tertiary">
            Justification{delayCase.category_label ? ` · ${delayCase.category_label}` : ""}
          </p>
          <p className="mt-1 text-13 whitespace-pre-wrap text-primary">{delayCase.justification}</p>
          {delayCase.requested_date && (
            <p className="mt-2 text-12 text-secondary">
              Proposed due date:{" "}
              <span className="font-medium text-primary">{formatDate(delayCase.requested_date)}</span>
              {delayCase.status === "approved" ? " (set)" : ""}
            </p>
          )}
        </div>
      )}
      {delayCase.can_submit && (
        <JustifyForm
          workspaceSlug={workspaceSlug}
          delayCase={delayCase}
          categories={categories}
          onDone={(next) => onChanged?.(next)}
        />
      )}
      {delayCase.can_decide && (
        <DecideForm workspaceSlug={workspaceSlug} delayCase={delayCase} onDone={(next) => onChanged?.(next)} />
      )}
      <div>
        <p className="mb-2 text-13 font-medium text-primary">History</p>
        <DeadlineTimeline decisions={delayCase.decisions ?? []} changes={delayCase.deadline_changes ?? []} />
      </div>
      {showWorkItemLink && workItemHref && (
        <Link
          href={workItemHref}
          className="inline-flex items-center gap-1 text-12 text-accent-primary hover:underline"
        >
          Open the work item <ExternalLink className="size-3" />
        </Link>
      )}
    </div>
  );
});

/** The case in a dialog (from the Approvals page or a notification link). */
export const DelayCaseModal = observer(function DelayCaseModal(props: {
  workspaceSlug: string;
  caseId: string | null;
  categories: TDelayCategoryOption[];
  onClose: () => void;
}) {
  const { workspaceSlug, caseId, categories, onClose } = props;
  const { data, error, mutate } = useSWR(caseId ? `DELAY_CASE_${workspaceSlug}_${caseId}` : null, () =>
    deadlineService.getCase(workspaceSlug, caseId!)
  );

  return (
    <ModalCore isOpen={!!caseId} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XXXL}>
      <div className="max-h-[80vh] overflow-y-auto p-5">
        {error ? (
          <p className="text-13 text-tertiary">This case couldn&apos;t be loaded, or you can&apos;t see it.</p>
        ) : !data ? (
          <Loader className="space-y-3">
            <Loader.Item height="40px" />
            <Loader.Item height="120px" />
          </Loader>
        ) : (
          <DelayCaseDetails
            workspaceSlug={workspaceSlug}
            delayCase={data}
            categories={categories}
            onChanged={(next) => void mutate(next, { revalidate: false })}
          />
        )}
      </div>
      <div className="flex justify-end border-t border-subtle px-5 py-3">
        <Button variant="secondary" size="sm" onClick={onClose}>
          Close
        </Button>
      </div>
    </ModalCore>
  );
});
