import { useState } from "react";
import { observer } from "mobx-react";
import { CalendarCheck2, CalendarClock, ListTodo, Users } from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EIssuesStoreType } from "@plane/types";
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
import { getDate, renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
// local
import type { TBacklogExitField, TBacklogExitRequest } from "./store";
import { backlogExitRequest, closeBacklogExit } from "./store";

const FIELD: Record<TBacklogExitField, { label: string; icon: LucideIcon }> = {
  start_date: { label: "Start date", icon: CalendarClock },
  target_date: { label: "Due date", icon: CalendarCheck2 },
  assignees: { label: "Assignee", icon: Users },
};

/** The window itself, for one refused move (remounted for each, so it starts empty). */
const BacklogExitForm = observer(function BacklogExitForm(props: { request: TBacklogExitRequest }) {
  const { request } = props;
  const { workspaceSlug, projectId, issueId, data, missing } = request;
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getProjectById } = useProject();
  const { getStateById } = useProjectState();
  // called on the store (its update needs the store itself)
  const { issues: projectIssues } = useIssues(EIssuesStoreType.PROJECT);
  const issue = getIssueById(issueId);
  const project = getProjectById(projectId);
  const targetState = getStateById(data.state_id ?? undefined);

  // what was already sent with the move (e.g. dates set while dragging) counts as filled in
  const [startDate, setStartDate] = useState<string | null>(data.start_date ?? issue?.start_date ?? null);
  const [targetDate, setTargetDate] = useState<string | null>(data.target_date ?? issue?.target_date ?? null);
  const [assigneeIds, setAssigneeIds] = useState<string[]>(data.assignee_ids ?? issue?.assignee_ids ?? []);
  const [saving, setSaving] = useState(false);

  const filled: Record<TBacklogExitField, boolean> = {
    start_date: !!startDate,
    target_date: !!targetDate,
    assignees: assigneeIds.length > 0,
  };
  const datesInOrder = !startDate || !targetDate || startDate <= targetDate;
  const ready = missing.every((field) => filled[field]) && datesInOrder;
  const key = project && issue ? `${project.identifier}-${issue.sequence_id}` : "This work item";

  const save = async () => {
    if (!ready || saving) return;
    setSaving(true);
    const details: Partial<typeof data> = {};
    if (missing.includes("start_date")) details.start_date = startDate;
    if (missing.includes("target_date")) details.target_date = targetDate;
    if (missing.includes("assignees")) details.assignee_ids = assigneeIds;
    try {
      // the details and the move together, so the server sees a planned work item leaving Backlog
      await projectIssues.updateIssue(workspaceSlug, projectId, issueId, { ...data, ...details });
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Moved",
        message: `${key} moved${targetState ? ` to ${targetState.name}` : ""}.`,
      });
      closeBacklogExit();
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
        <span className="grid size-9 flex-shrink-0 place-items-center rounded-lg bg-warning-subtle text-warning-primary">
          <ListTodo className="size-4.5" />
        </span>
        <div className="min-w-0">
          <h3 className="text-16 font-semibold text-primary">Plan it before it leaves Backlog</h3>
          <p className="mt-0.5 text-13 text-secondary">
            <span className="font-medium text-primary">{key}</span>
            {issue?.name ? ` · ${issue.name}` : ""}
            {targetState ? (
              <>
                {" "}
                is moving to <span className="font-medium text-primary">{targetState.name}</span>.
              </>
            ) : null}
          </p>
        </div>
      </div>

      <div className="mt-4 divide-y divide-subtle rounded-lg border border-subtle">
        {missing.map((field) => {
          const { label, icon: Icon } = FIELD[field];
          return (
            <div key={field} className="flex items-center gap-3 px-3 py-2.5">
              <Icon className="size-4 flex-shrink-0 text-tertiary" />
              <span className="w-24 flex-shrink-0 text-13 text-secondary">{label}</span>
              <div className="min-w-0 flex-1">
                {field === "assignees" ? (
                  <MemberDropdown
                    anyoneInWorkspace
                    value={assigneeIds}
                    onChange={(value) => setAssigneeIds(value)}
                    projectId={projectId}
                    placeholder="Choose who works on it"
                    multiple
                    buttonVariant="border-with-text"
                    buttonContainerClassName="w-full text-left"
                    buttonClassName="w-full justify-start"
                    className="w-full"
                  />
                ) : (
                  <DateDropdown
                    value={field === "start_date" ? startDate : targetDate}
                    onChange={(value) => {
                      const date = value ? (renderFormattedPayloadDate(value) ?? null) : null;
                      if (field === "start_date") setStartDate(date);
                      else setTargetDate(date);
                    }}
                    minDate={field === "target_date" && startDate ? (getDate(startDate) ?? undefined) : undefined}
                    maxDate={field === "start_date" && targetDate ? (getDate(targetDate) ?? undefined) : undefined}
                    placeholder={`Set the ${label.toLowerCase()}`}
                    buttonVariant="border-with-text"
                    buttonContainerClassName="w-full text-left"
                    buttonClassName="w-full justify-start"
                    className="w-full"
                  />
                )}
              </div>
            </div>
          );
        })}
      </div>
      {!datesInOrder && (
        <p className="mt-2 text-12 text-danger-primary">The due date can't be before the start date.</p>
      )}
      <p className="mt-3 text-12 text-tertiary">
        Work items leave Backlog with a start date, a due date and someone to work on them.
      </p>

      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" size="sm" onClick={closeBacklogExit}>
          Keep in Backlog
        </Button>
        <Button variant="primary" size="sm" onClick={() => void save()} disabled={!ready} loading={saving}>
          Save and move
        </Button>
      </div>
    </div>
  );
});

/**
 * Asks for what a work item still needs when a move out of Backlog was refused for it (from a board, a list, the
 * state menu or the work item itself), then makes the move with it.
 */
export const BacklogExitModal = observer(function BacklogExitModal() {
  const request = backlogExitRequest.get();
  return (
    <ModalCore
      isOpen={!!request}
      handleClose={closeBacklogExit}
      position={EModalPosition.CENTER}
      width={EModalWidth.LG}
    >
      {request && <BacklogExitForm key={`${request.issueId}-${request.data.state_id}`} request={request} />}
    </ModalCore>
  );
});
