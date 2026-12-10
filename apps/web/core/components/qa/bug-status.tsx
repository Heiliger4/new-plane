import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaBug, TQaStatusChange, TQaStatusRef } from "@plane/types";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { useGlobalTeams } from "@/components/project-teamspaces/global/use-global-teams";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { inputClass, labelClass, qaToastError, qaToastSuccess } from "./helpers";
import { useQaDefectStatuses } from "./result-values";
import { qaStatusIcon } from "./icons";
import { QaSelect } from "./select";

/** A defect status as a pill: its colour dot and name. */
export function QaStatusPill(props: { status: TQaStatusRef | null | undefined; className?: string }) {
  if (!props.status) return <span className="text-12 text-tertiary">—</span>;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border border-subtle px-2 py-0.5 text-12 whitespace-nowrap text-primary",
        props.className
      )}
    >
      {qaStatusIcon(props.status.kind, props.status.color)}
      {props.status.name}
    </span>
  );
}

type ControlProps = {
  workspaceSlug: string;
  projectId: string;
  bugId: string;
  status: TQaStatusRef | null;
  disabled?: boolean;
  /** the statuses the person may move it to, by the tracker's workflow (all when not given) */
  allowedStatusIds?: string[];
  /** whether the person may change it at its current status */
  canChange?: boolean;
  onChanged: (bug: TQaBug) => void;
};

/**
 * Move a defect to another status, with an optional note kept in its history. A Passed or Failed retest status also
 * records that result on its case while the run is open.
 */
export const QaBugStatusControl = observer(function QaBugStatusControl(props: ControlProps) {
  const { workspaceSlug, projectId, bugId, status, disabled, onChanged, allowedStatusIds, canChange = true } = props;
  const { data: statuses = [] } = useQaDefectStatuses(workspaceSlug);
  const { teams } = useGlobalTeams(workspaceSlug);
  const current = statuses.find((s) => s.id === status?.id);
  const editorNames = (current?.edit_team_ids ?? [])
    .map((id) => teams.find((t) => t.id === id)?.name)
    .filter(Boolean)
    .join(", ");
  const choices = statuses.filter((s) => s.id !== status?.id && (!allowedStatusIds || allowedStatusIds.includes(s.id)));
  const [target, setTarget] = useState("");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const picked = statuses.find((s) => s.id === target);

  const save = async () => {
    if (!target) return;
    setSaving(true);
    try {
      const bug = await qaService.updateBugStatus(workspaceSlug, projectId, bugId, target, note);
      onChanged(bug);
      setTarget("");
      setNote("");
      qaToastSuccess(
        `Moved to ${bug.status?.name ?? "the new status"}`,
        bug.case_updated
          ? `The case is now ${picked?.kind === "passed" ? "Passed" : "Failed"} in ${bug.case?.run_name ?? "its run"}.`
          : undefined
      );
    } catch (error) {
      qaToastError(error);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex flex-col gap-2">
      <span className={labelClass}>Status</span>
      <div className="flex flex-wrap items-center gap-2">
        <QaStatusPill status={status} className="py-1" />
        {!disabled && canChange && choices.length > 0 && (
          <QaSelect
            variant="inline"
            ariaLabel="Move to status"
            value={target}
            placeholder="Move to…"
            onChange={setTarget}
            options={choices.map((s) => ({ value: s.id, label: s.name, icon: qaStatusIcon(s.kind, s.color) }))}
          />
        )}
      </div>
      {!disabled && !canChange && (
        <p className="text-12 text-tertiary">
          {editorNames ? `${editorNames} handle${editorNames.includes(",") ? "" : "s"} it while ${status?.name}.` : ""}
        </p>
      )}
      {picked && (
        <div className="flex flex-col gap-2 rounded-md bg-layer-1 p-3">
          {(picked.kind === "passed" || picked.kind === "failed") && (
            <p className="text-12 text-secondary">
              This is a retest: the case is also recorded as {picked.kind === "passed" ? "Passed" : "Failed"} if its
              test run is still open.
            </p>
          )}
          <textarea
            className={inputClass}
            rows={2}
            value={note}
            placeholder="A note for the history (optional): build, what changed…"
            aria-label="Note"
            onChange={(e) => setNote(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" size="sm" onClick={() => setTarget("")} disabled={saving}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" loading={saving} onClick={() => void save()}>
              Move to {picked.name}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
});

/** The status changes of a defect, oldest first. */
export function QaStatusHistory(props: { history: TQaStatusChange[]; nameOf: (id: string | null) => string }) {
  if (!props.history.length) return <p className="text-12 text-tertiary">No status changes yet.</p>;
  return (
    <ol className="flex flex-col gap-3 border-l border-subtle pl-4">
      {props.history.map((change) => (
        <li key={change.id} className="relative text-12">
          <span
            className="border-surface-1 absolute top-1 -left-[21px] h-2.5 w-2.5 rounded-full border-2"
            style={{ backgroundColor: change.to_color ?? "var(--text-color-tertiary, #8A8F98)" }}
          />
          <div className="text-primary">
            {change.from_name ? (
              <>
                {change.from_name} → <b>{change.to_name}</b>
              </>
            ) : (
              <b>{change.to_name}</b>
            )}
          </div>
          <div className="text-tertiary">
            {props.nameOf(change.actor_id)} · {renderFormattedDate(change.created_at)}
          </div>
          {change.note && <p className="mt-1 whitespace-pre-wrap text-secondary">{change.note}</p>}
        </li>
      ))}
    </ol>
  );
}
