import { useState } from "react";
import { observer } from "mobx-react";
import { ArrowRightLeft, CalendarCheck2, CalendarClock, CircleDot, Signal, Users } from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TIssue, TIssuePriorities } from "@plane/types";
import { EIssuesStoreType } from "@plane/types";
import { EModalPosition, EModalWidth, ModalCore, TextArea } from "@plane/ui";
import { getDate, renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
import { PriorityDropdown } from "@/components/dropdowns/priority";
import { StateDropdown } from "@/components/dropdowns/state/dropdown";
import { useStateMemberIds } from "@/components/project-states/use-state-member-ids";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
// local
import type { THandoffKind, THandoffRequest } from "./store";
import { closeHandoff, handoffRequest } from "./store";

const TITLE: Record<THandoffKind, string> = {
  handoff: "Hand over",
  send_back: "Send back",
  resume: "Resume",
};

function Row(props: { icon: LucideIcon; label: string; children: React.ReactNode }) {
  const { icon: Icon, label, children } = props;
  return (
    <div className="flex items-center gap-3 px-3 py-2.5">
      <Icon className="size-4 flex-shrink-0 text-tertiary" />
      <span className="w-24 flex-shrink-0 text-13 text-secondary">{label}</span>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

const FIELD_BUTTON = {
  buttonVariant: "border-with-text",
  // one height for every field (state, people, dates, priority)
  buttonContainerClassName: "w-full h-8 text-left",
  buttonClassName: "w-full h-8 justify-start",
  className: "w-full h-8",
} as const;

/** The window for one refused move (remounted for each, so it starts from the item and the server's suggestion). */
const HandoffForm = observer(function HandoffForm(props: { request: THandoffRequest }) {
  const { request } = props;
  const { workspaceSlug, projectId, issueId, data, needs } = request;
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getProjectById } = useProject();
  const { getStateById, getProjectStateIds } = useProjectState();
  const { issues: projectIssues } = useIssues(EIssuesStoreType.PROJECT);
  const issue = getIssueById(issueId);
  const project = getProjectById(projectId);
  // the state it moves to (can be changed here)
  const [stateId, setStateId] = useState<string>(needs.state_id);
  const targetState = getStateById(stateId);
  const changedState = stateId !== needs.state_id;
  // every other state: a work state starts a new stretch, the rest (done, on hold, backlog) is an ordinary move
  const otherStateIds = (getProjectStateIds(projectId) ?? []).filter((id) => id !== issue?.state_id);
  const otherAllowed = useStateMemberIds(projectId, stateId, []);
  // who may be assigned in it: the server's list for the state it asked about, else that state's teamspaces
  const allowed = changedState ? (otherAllowed ?? null) : needs.member_ids;

  const startingAssignees = (data.assignee_ids ?? issue?.assignee_ids ?? []).filter(
    (id) => !needs.needs_assignees || !allowed || allowed.includes(id)
  );
  const [assigneeIds, setAssigneeIds] = useState<string[]>(
    startingAssignees.length ? startingAssignees : (needs.suggested_assignee_ids ?? [])
  );
  // starts from the suggestion (rework, resume), else the item's current due date while it hasn't passed
  const currentDue = (data.target_date ?? issue?.target_date ?? needs.previous_due_date ?? null)?.slice(0, 10) ?? null;
  const todayKey = renderFormattedPayloadDate(new Date()) ?? "";
  const [dueDate, setDueDate] = useState<string | null>(
    needs.suggested_due_date ?? (currentDue && currentDue >= todayKey ? currentDue : null)
  );
  const [startDate, setStartDate] = useState<string | null>(data.start_date ?? issue?.start_date ?? null);
  const [priority, setPriority] = useState<TIssuePriorities>(data.priority ?? issue?.priority ?? "none");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);

  const today = renderFormattedPayloadDate(new Date()) ?? "";
  const shownAssignees = allowed ? assigneeIds.filter((id) => allowed.includes(id)) : assigneeIds;
  const datesInOrder = !startDate || !dueDate || startDate <= dueDate;
  // sent back: no dates here, the people reworking it set them
  const askDates = changedState || needs.needs_dates !== false;
  const ready =
    (!askDates || (!!dueDate && dueDate >= today && datesInOrder)) && (!allowed || shownAssignees.length > 0);
  const goesToApproval =
    !changedState &&
    !!dueDate &&
    (needs.needs_approval || (!!needs.suggested_due_date && dueDate > needs.suggested_due_date));
  const key = project && issue ? `${project.identifier}-${issue.sequence_id}` : "This work item";

  const save = async () => {
    if (!ready || saving) return;
    setSaving(true);
    // only what changed goes with the move: an unchanged field would still need the teamspace's edit permission
    const update: Partial<TIssue> & { handoff: { due_date: string | null; note: string } } = {
      ...data,
      state_id: stateId,
      assignee_ids: shownAssignees,
      handoff: { due_date: askDates ? dueDate : null, note: note.trim() },
    };
    if (askDates && startDate !== (issue?.start_date ?? null)) update.start_date = startDate;
    if (priority !== (issue?.priority ?? "none")) update.priority = priority;
    try {
      await projectIssues.updateIssue(workspaceSlug, projectId, issueId, update as Partial<TIssue>);
      // the state picked here needs its own window (e.g. a send-back): that one is open now
      if (handoffRequest.get() !== request) return;
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Moved",
        message: goesToApproval ? `${key} moved. The later date is in Approvals.` : `${key} moved.`,
      });
      closeHandoff();
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not moved",
        message: (error as { error?: string } | undefined)?.error ?? "Something went wrong. Try again.",
      });
      setSaving(false);
    }
  };

  return (
    <div className="p-5">
      <div className="flex items-start gap-3">
        <span className="grid size-9 flex-shrink-0 place-items-center rounded-lg bg-accent-subtle text-accent-primary">
          <ArrowRightLeft className="size-4.5" />
        </span>
        <div className="min-w-0">
          <h3 className="text-16 font-semibold text-primary">
            {changedState ? "Move" : TITLE[needs.kind]}
            {targetState ? ` to ${targetState.name}` : ""}
          </h3>
          <p className="mt-0.5 truncate text-13 text-secondary">
            <span className="font-medium text-primary">{key}</span>
            {issue?.name ? ` · ${issue.name}` : ""}
          </p>
        </div>
      </div>

      <div className="mt-4 divide-y divide-subtle rounded-lg border border-subtle">
        <Row icon={CircleDot} label="State">
          <StateDropdown
            value={stateId}
            onChange={(value) => setStateId(value)}
            projectId={projectId}
            stateIds={otherStateIds}
            {...FIELD_BUTTON}
          />
        </Row>
        <Row icon={Users} label="Assignees">
          <MemberDropdown
            value={shownAssignees}
            onChange={(value) => setAssigneeIds(value)}
            projectId={projectId}
            memberIds={allowed ?? undefined}
            placeholder="Choose"
            multiple
            {...FIELD_BUTTON}
          />
        </Row>
        {askDates && (
          <>
            <Row icon={CalendarCheck2} label="Due date">
              <div className="flex items-center gap-2">
                <DateDropdown
                  value={dueDate}
                  onChange={(value) => setDueDate(value ? (renderFormattedPayloadDate(value) ?? null) : null)}
                  minDate={getDate(startDate && startDate > today ? startDate : today) ?? undefined}
                  placeholder="Set"
                  {...FIELD_BUTTON}
                />
                {goesToApproval && (
                  <span className="flex-shrink-0 rounded-sm bg-warning-subtle px-1.5 py-0.5 text-11 text-warning-primary">
                    Approval
                  </span>
                )}
              </div>
            </Row>
            <Row icon={CalendarClock} label="Start date">
              <DateDropdown
                value={startDate}
                onChange={(value) => setStartDate(value ? (renderFormattedPayloadDate(value) ?? null) : null)}
                maxDate={dueDate ? (getDate(dueDate) ?? undefined) : undefined}
                placeholder="Set"
                {...FIELD_BUTTON}
              />
            </Row>
          </>
        )}
        <Row icon={Signal} label="Priority">
          <PriorityDropdown value={priority} onChange={(value) => setPriority(value)} {...FIELD_BUTTON} />
        </Row>
      </div>
      <TextArea
        className="mt-3 min-h-16 w-full text-13"
        value={note}
        onChange={(event) => setNote(event.target.value)}
        placeholder="Note"
      />
      {askDates && needs.suggested_due_date && (
        <p className="mt-2 text-12 text-tertiary">Suggested: {needs.suggested_due_date}</p>
      )}
      {!askDates && <p className="mt-2 text-12 text-tertiary">Dates are set by the team lead.</p>}

      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" size="sm" onClick={closeHandoff}>
          Cancel
        </Button>
        <Button variant="primary" size="sm" onClick={() => void save()} disabled={!ready} loading={saving}>
          Move
        </Button>
      </div>
    </div>
  );
});

/** Asks for the next stretch's assignees and due date when a move hands work over, sends it back or resumes it. */
export const HandoffModal = observer(function HandoffModal() {
  const request = handoffRequest.get();
  return (
    <ModalCore isOpen={!!request} handleClose={closeHandoff} position={EModalPosition.CENTER} width={EModalWidth.LG}>
      {request && <HandoffForm key={`${request.issueId}-${request.needs.state_id}`} request={request} />}
    </ModalCore>
  );
});
