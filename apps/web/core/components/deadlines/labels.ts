import type { TDelayCase, TDelayCaseStatus, TDelayDecision } from "@/services/deadline.service";

export const STATUS_LABEL: Record<TDelayCaseStatus, string> = {
  awaiting_justification: "Waiting for the justification",
  pending_lead: "Waiting for the team lead",
  pending_director: "Waiting for the director",
  pending_cto: "Waiting for the CTO",
  pending_admin: "Waiting for final approval",
  approved: "Approved (justified)",
  rejected: "Rejected (can be resubmitted)",
  cancelled: "Cancelled",
};

export const STATUS_TONE: Record<TDelayCaseStatus, string> = {
  awaiting_justification: "bg-danger-subtle text-danger-primary",
  pending_lead: "bg-warning-subtle text-warning-primary",
  pending_director: "bg-warning-subtle text-warning-primary",
  pending_cto: "bg-warning-subtle text-warning-primary",
  pending_admin: "bg-warning-subtle text-warning-primary",
  approved: "bg-success-subtle text-success-primary",
  rejected: "bg-danger-subtle text-danger-primary",
  cancelled: "bg-layer-2 text-tertiary",
};

export const DECISION_LABEL: Record<TDelayDecision["decision"], string> = {
  opened: "Case opened",
  submitted: "Justification submitted",
  approved: "Approved",
  returned: "Sent back to the developer",
  rejected: "Rejected",
  skipped: "Step skipped",
  escalated: "Escalated",
  forwarded: "Sent to the CTO",
  reassigned: "Reassigned",
  cancelled: "Cancelled",
};

export const ACTING_AS_LABEL: Record<string, string> = {
  team_lead: "Team Lead",
  director: "Director",
  cto: "CTO",
  admin: "Admin",
};

export const formatDate = (value: string | null | undefined) =>
  value
    ? new Date(`${value.length === 10 ? `${value}T00:00:00` : value}`).toLocaleDateString(undefined, {
        day: "numeric",
        month: "short",
        year: "numeric",
      })
    : "—";

export const formatDateTime = (value: string | null | undefined) =>
  value
    ? new Date(value).toLocaleString(undefined, {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";

export const caseTitle = (delayCase: Pick<TDelayCase, "issue_identifier" | "issue_name">) =>
  `${delayCase.issue_identifier} · ${delayCase.issue_name}`;
