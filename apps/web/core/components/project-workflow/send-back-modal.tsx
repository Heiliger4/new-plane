import { useEffect, useState } from "react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TFeatureWorkflow, TFeatureWorkflowStep, TWorkflowStepItem } from "@plane/types";
import { EModalPosition, EModalWidth, Input, ModalCore, TextArea } from "@plane/ui";
import { cn } from "@plane/utils";
// local imports
import { workflowService } from "./helpers";

type Props = {
  workspaceSlug: string;
  projectId: string;
  workflow: TFeatureWorkflow;
  step: TFeatureWorkflowStep;
  item: TWorkflowStepItem;
  onClose: () => void;
  onDone: (workflow: TFeatureWorkflow) => void;
};

export function WorkflowSendBackModal(props: Props) {
  const { workspaceSlug, projectId, workflow, step, item, onClose, onDone } = props;
  const ref = (sequence: number) => `${workflow.feature.project_identifier}-${sequence}`;
  const choices = workflow.steps
    .filter((other) => step.send_back_to.includes(other.id))
    .flatMap((other) => other.items.map((target) => ({ step: other, target })));
  const [to, setTo] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [bugName, setBugName] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setTo(choices.length === 1 ? [choices[0].target.issue_id] : []);
    setReason("");
    setBugName("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [item.issue_id]);

  const needsBug = step.send_back_needs_bug;
  const ready = to.length > 0 && reason.trim() && (!needsBug || bugName.trim());
  const picked = choices.filter((choice) => to.includes(choice.target.issue_id));

  const submit = async () => {
    if (!ready) return;
    setSaving(true);
    try {
      const result = await workflowService.sendBack(workspaceSlug, projectId, item.issue_id, {
        to,
        reason: reason.trim(),
        bug_name: bugName.trim() || undefined,
      });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Sent back", message: `${picked.length} item(s) reopened.` });
      onDone(result);
    } catch (error) {
      const message = (error as { error?: string } | undefined)?.error ?? "Couldn't send it back.";
      setToast({ type: TOAST_TYPE.ERROR, title: "Not sent back", message });
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalCore isOpen handleClose={onClose} position={EModalPosition.CENTER} width={EModalWidth.XL}>
      <div className="flex flex-col gap-4 p-5">
        <div>
          <h3 className="text-16 font-semibold text-primary">Send back {ref(item.sequence_id)}</h3>
          <p className="text-12 text-tertiary">{item.name}</p>
        </div>

        <div className="flex flex-col gap-1.5">
          <span className="text-12 font-medium text-secondary">Back to</span>
          {choices.length === 0 && <span className="text-12 text-tertiary">Nothing to send it back to.</span>}
          {choices.map(({ step: other, target }) => {
            const on = to.includes(target.issue_id);
            return (
              <button
                key={target.issue_id}
                type="button"
                aria-pressed={on}
                onClick={() => setTo(on ? to.filter((id) => id !== target.issue_id) : [...to, target.issue_id])}
                className={cn(
                  "flex items-center gap-2 rounded-md border px-3 py-2 text-left text-13",
                  on ? "border-accent-strong bg-accent-subtle" : "border-subtle hover:bg-layer-1"
                )}
              >
                <span className="font-medium text-primary">{other.name}</span>
                {target.team_name && <span className="text-tertiary">· {target.team_name}</span>}
                <span className="truncate text-secondary">
                  · {ref(target.sequence_id)} {target.name}
                </span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-col gap-1.5">
          <label htmlFor="workflow-send-back-reason" className="text-12 font-medium text-secondary">
            Reason
          </label>
          <TextArea
            id="workflow-send-back-reason"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="What's wrong?"
            className="min-h-[72px] text-13"
          />
        </div>

        <label className="flex flex-col gap-1.5">
          <span className="text-12 font-medium text-secondary">New bug {needsBug ? "(needed)" : "(optional)"}</span>
          <Input
            value={bugName}
            onChange={(event) => setBugName(event.target.value)}
            placeholder="e.g. Receipt shows the wrong amount"
          />
        </label>

        <div className="flex flex-col gap-1 rounded-md bg-layer-1 p-3 text-12 text-secondary">
          <span className="font-medium text-primary">What happens</span>
          {picked.length === 0 ? (
            <span>Pick what to send it back to.</span>
          ) : (
            picked.map(({ target }) => (
              <span key={target.issue_id}>
                {ref(target.sequence_id)} → In Progress, same assignees, Reworked ×{target.rework_count + 1}, the reason
                as a comment
              </span>
            ))
          )}
          <span>
            {ref(item.sequence_id)} and the steps after the reopened ones wait in Backlog until it's done again.
          </span>
          {bugName.trim() && <span>The bug is added under the feature, linked and assigned to the same people.</span>}
        </div>

        <div className="flex justify-end gap-2">
          <Button variant="secondary" size="lg" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" size="lg" onClick={submit} loading={saving} disabled={!ready}>
            Send back
          </Button>
        </div>
      </div>
    </ModalCore>
  );
}
