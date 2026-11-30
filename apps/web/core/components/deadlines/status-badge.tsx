import { observer } from "mobx-react";
// plane imports
import { cn } from "@plane/utils";
// services
import type { TDelayCase } from "@/services/deadline.service";
// local
import { STATUS_LABEL, STATUS_TONE } from "./labels";
import { PersonChip } from "./person-chip";

/** Who an open case waits on (the developer for the justification, else the current approvers) */
export const waitingOnIds = (delayCase: TDelayCase) => {
  if (!delayCase.is_open) return [];
  if (delayCase.step === "developer") return delayCase.developer_id ? [delayCase.developer_id] : [];
  return delayCase.current_approver_ids;
};

/**
 * A case's status: while it's open, the people it waits on (picture and name; a click enlarges the picture), else
 * how it ended. `compact` (list rows) shows the first person and how many more.
 */
export const CaseStatusBadge = observer(function CaseStatusBadge(props: { delayCase: TDelayCase; compact?: boolean }) {
  const { delayCase, compact = false } = props;
  const ids = waitingOnIds(delayCase);
  // the developer shows with their teamspace, the approvers with their role
  const role = delayCase.step_label || undefined;
  if (ids.length === 0) {
    return (
      <span
        className={cn("rounded-sm px-2 py-0.5 text-11 font-medium whitespace-nowrap", STATUS_TONE[delayCase.status])}
      >
        {STATUS_LABEL[delayCase.status]}
      </span>
    );
  }
  const shown = compact ? ids.slice(0, 1) : ids;
  return (
    <span className="inline-flex flex-wrap items-center justify-end gap-1.5">
      <span className="text-11 whitespace-nowrap text-tertiary">
        {delayCase.step === "developer" || !role ? "Waiting for" : `Waiting for the ${role}`}
      </span>
      {shown.map((id) => (
        <PersonChip key={id} memberId={id} subtitle={role} />
      ))}
      {compact && ids.length > 1 && <span className="text-11 text-tertiary">+{ids.length - 1}</span>}
    </span>
  );
});
