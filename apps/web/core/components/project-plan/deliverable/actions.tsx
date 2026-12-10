import { useState } from "react";
import { observer } from "mobx-react";
import { Check, Plus, X } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TPlanDeliverableDetail } from "@plane/types";
import { cn, renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
// hooks
import { useUser } from "@/hooks/store/user";
// local imports
import { getPlanErrorMessage, planService, shortDate, useMemberName } from "../helpers";

type Props = {
  workspaceSlug: string;
  projectId: string;
  deliverable: TPlanDeliverableDetail;
  onChange: () => void;
};

/** Short to-dos with a person and a deadline; the assignee may tick theirs. */
export const DeliverableActions = observer(function DeliverableActions(props: Props) {
  const { workspaceSlug, projectId, deliverable, onChange } = props;
  const { data: currentUser } = useUser();
  const memberName = useMemberName();
  const [title, setTitle] = useState("");
  const [assignee, setAssignee] = useState<string | null>(null);
  const [due, setDue] = useState<string | null>(null);
  const canKeep = deliverable.can_keep;

  const run = async (action: () => Promise<unknown>) => {
    try {
      await action();
      onChange();
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getPlanErrorMessage(error) });
    }
  };

  const add = async () => {
    if (!title.trim()) return;
    await run(() =>
      planService.createAction(workspaceSlug, projectId, deliverable.id, {
        title: title.trim(),
        assignee_id: assignee,
        due_date: due,
      })
    );
    setTitle("");
    setAssignee(null);
    setDue(null);
  };

  return (
    <section className="space-y-2">
      <h3 className="text-14 font-medium text-primary">Actions</h3>
      <div className="divide-y divide-subtle rounded-md border border-subtle">
        {deliverable.actions.map((action) => {
          const canTick = canKeep || action.assignee_id === currentUser?.id;
          const late =
            !action.done_at && action.due_date && new Date(action.due_date) < new Date(new Date().toDateString());
          return (
            <div key={action.id} className="flex items-center gap-2 px-3 py-2 text-13">
              <button
                type="button"
                disabled={!canTick}
                onClick={() =>
                  void run(() =>
                    planService.updateAction(workspaceSlug, projectId, deliverable.id, action.id, {
                      done: !action.done_at,
                    })
                  )
                }
                className={cn("grid h-4 w-4 flex-shrink-0 place-items-center rounded border border-strong", {
                  "border-success-primary bg-success-primary text-on-color": action.done_at,
                })}
                aria-label={action.done_at ? "Mark not done" : "Mark done"}
              >
                {action.done_at && <Check className="h-3 w-3" />}
              </button>
              <span className={cn("flex-grow text-primary", { "text-tertiary line-through": action.done_at })}>
                {action.title}
              </span>
              <span className={cn("text-12 text-tertiary", { "text-danger-primary": late })}>
                {[memberName(action.assignee_id), shortDate(action.due_date)].filter(Boolean).join(" · ")}
              </span>
              {canKeep && (
                <button
                  type="button"
                  className="grid h-6 w-6 place-items-center rounded text-tertiary hover:bg-layer-1 hover:text-danger-primary"
                  onClick={() =>
                    void run(() => planService.deleteAction(workspaceSlug, projectId, deliverable.id, action.id))
                  }
                  aria-label="Delete action"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          );
        })}
        {canKeep && (
          <form
            className="flex items-center gap-2 px-3 py-2"
            onSubmit={(event) => {
              event.preventDefault();
              void add();
            }}
          >
            <Plus className="h-3.5 w-3.5 flex-shrink-0 text-tertiary" />
            <input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Add action"
              className="flex-grow bg-transparent text-13 text-primary outline-none placeholder:text-placeholder"
            />
            <div className="h-6">
              <MemberDropdown
                showUserDetails
                projectId={projectId}
                value={assignee}
                onChange={(id) => setAssignee(id === assignee ? null : id)}
                multiple={false}
                buttonVariant="transparent-with-text"
                placeholder="Who"
              />
            </div>
            <div className="h-6">
              <DateDropdown
                value={due}
                onChange={(date) => setDue(date ? (renderFormattedPayloadDate(date) ?? null) : null)}
                buttonVariant="transparent-with-text"
                placeholder="When"
              />
            </div>
          </form>
        )}
        {!canKeep && deliverable.actions.length === 0 && (
          <div className="px-3 py-3 text-12 text-tertiary">No actions.</div>
        )}
      </div>
    </section>
  );
});
