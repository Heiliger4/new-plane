// plane imports
import { PriorityIcon, StateGroupIcon } from "@plane/propel/icons";
import type { TQaDefectStatusKind, TQaIssuePriority, TStateGroups } from "@plane/types";

/** A defect status kind shown with the work item state icon of the nearest group. */
const STATUS_GROUP: Record<TQaDefectStatusKind, TStateGroups> = {
  open: "unstarted",
  in_progress: "started",
  ready_for_test: "started",
  failed: "started",
  passed: "completed",
  blocked: "backlog",
  closed: "completed",
};

/** A QA priority, with the icon of the work item priority it maps to. */
export const qaPriorityIcon = (priority: TQaIssuePriority) => (
  <PriorityIcon priority={priority} size={14} withContainer />
);

/** A defect status, with the work item state icon, in the status's colour. */
export const qaStatusIcon = (kind: TQaDefectStatusKind, color: string) => (
  <StateGroupIcon stateGroup={STATUS_GROUP[kind] ?? "unstarted"} color={color} className="size-3.5" />
);
