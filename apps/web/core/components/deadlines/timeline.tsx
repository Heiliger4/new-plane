import {
  CalendarClock,
  CheckCircle2,
  CircleDot,
  CornerUpLeft,
  Forward,
  Send,
  SkipForward,
  XCircle,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { cn } from "@plane/utils";
// services
import type { TDeadlineChange, TDelayDecision } from "@/services/deadline.service";
// local
import { PersonChip } from "./person-chip";
import { ACTING_AS_LABEL, DECISION_LABEL, formatDate, formatDateTime } from "./labels";

const DECISION_ICON: Record<TDelayDecision["decision"], { icon: LucideIcon; tone: string }> = {
  opened: { icon: CircleDot, tone: "text-danger-primary" },
  submitted: { icon: Send, tone: "text-accent-primary" },
  approved: { icon: CheckCircle2, tone: "text-success-primary" },
  returned: { icon: CornerUpLeft, tone: "text-warning-primary" },
  rejected: { icon: XCircle, tone: "text-danger-primary" },
  skipped: { icon: SkipForward, tone: "text-tertiary" },
  escalated: { icon: Forward, tone: "text-warning-primary" },
  forwarded: { icon: Forward, tone: "text-accent-primary" },
  reassigned: { icon: Forward, tone: "text-tertiary" },
  cancelled: { icon: XCircle, tone: "text-tertiary" },
};

const CHANGE_STATUS: Record<TDeadlineChange["status"], string> = {
  approved: "approved",
  pending: "waiting for approval",
  rejected: "rejected",
  superseded: "replaced by a later change",
};

type TEntry =
  | { kind: "decision"; at: string; decision: TDelayDecision }
  | { kind: "change"; at: string; change: TDeadlineChange };

/** Due date changes and case decisions, oldest first, each with who, as which role, when and the comment. */
export function DeadlineTimeline(props: { decisions: TDelayDecision[]; changes: TDeadlineChange[] }) {
  const { decisions, changes } = props;
  const entries: TEntry[] = [
    ...changes.map((change): TEntry => ({ kind: "change", at: change.created_at, change })),
    ...decisions.map((decision): TEntry => ({ kind: "decision", at: decision.created_at, decision })),
  ];
  // a new array, so sorting it in place is safe (toSorted is newer than the build target)
  // oxlint-disable-next-line unicorn/no-array-sort
  entries.sort((a, b) => a.at.localeCompare(b.at));

  if (entries.length === 0) return <p className="text-12 text-tertiary">Nothing recorded yet.</p>;

  return (
    <ol className="relative space-y-4 border-l border-subtle pl-4">
      {entries.map((entry) => {
        if (entry.kind === "change") {
          const { change } = entry;
          return (
            <li key={`change-${change.id}`} className="relative">
              <CalendarClock className="absolute top-0.5 -left-[23px] size-3.5 bg-surface-1 text-secondary" />
              <p className="text-13 text-primary">
                <span className="font-medium">{change.requested_by_name || "Someone"}</span> moved the due date{" "}
                {change.previous_date ? `from ${formatDate(change.previous_date)} ` : ""}to{" "}
                <span className="font-medium">{change.target_date ? formatDate(change.target_date) : "none"}</span>
                <span
                  className={cn("ml-1.5 rounded-sm px-1.5 py-0.5 text-10 font-medium", {
                    "bg-success-subtle text-success-primary": change.status === "approved",
                    "bg-warning-subtle text-warning-primary": change.status === "pending",
                    "bg-danger-subtle text-danger-primary": change.status === "rejected",
                    "bg-layer-2 text-tertiary": change.status === "superseded",
                  })}
                >
                  {CHANGE_STATUS[change.status]}
                </span>
              </p>
              <p className="text-11 text-tertiary">
                {formatDateTime(change.created_at)}
                {change.decided_by_name && change.status !== "superseded"
                  ? ` · decided by ${change.decided_by_name} ${formatDateTime(change.decided_at)}`
                  : ""}
              </p>
              {change.comment && <p className="mt-0.5 text-12 text-secondary">“{change.comment}”</p>}
            </li>
          );
        }
        const { decision } = entry;
        const meta = DECISION_ICON[decision.decision];
        // the developer shows with their teamspace (from the server), the approvers with their role
        const role = decision.acting_as_label || ACTING_AS_LABEL[decision.acting_as] || undefined;
        return (
          <li key={`decision-${decision.id}`} className="relative">
            {/* the icon sits on the middle of the first row, whose height the person chip sets */}
            <meta.icon className={cn("absolute top-[5px] -left-[23px] size-3.5 bg-surface-1", meta.tone)} />
            <div className="flex min-h-6 flex-wrap items-center gap-x-2 gap-y-1 text-13 text-primary">
              <span className="font-medium">{DECISION_LABEL[decision.decision]}</span>
              {decision.actor_id && <PersonChip memberId={decision.actor_id} subtitle={role} size={18} />}
              {!decision.actor_id && decision.step !== "system" && (
                <span className="text-tertiary">· {decision.step_label}</span>
              )}
            </div>
            <p className="mt-1 flex flex-wrap items-center gap-1.5 text-11 text-tertiary">
              {formatDateTime(decision.created_at)}
              {decision.date && ["submitted", "approved", "forwarded"].includes(decision.decision) && (
                <span className="rounded-sm bg-layer-2 px-1.5 py-0.5 text-10 font-medium text-secondary">
                  due date {formatDate(decision.date)}
                </span>
              )}
            </p>
            {decision.comment && <p className="mt-1 text-12 text-secondary">“{decision.comment}”</p>}
            {decision.decision === "submitted" && decision.justification && (
              <p className="mt-1 rounded-md bg-layer-1 px-2 py-1 text-12 whitespace-pre-wrap text-secondary">
                {decision.justification}
              </p>
            )}
          </li>
        );
      })}
    </ol>
  );
}
