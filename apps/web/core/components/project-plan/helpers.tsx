import { useParams } from "next/navigation";
import { Clock } from "lucide-react";
import { StateGroupIcon } from "@plane/propel/icons";
import type { TPlanDeliverableStatus, TPlanHealth, TStateGroups } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { ProjectPlanService } from "@/services/project-plan.service";

export const planService = new ProjectPlanService();

export const planKey = (projectId: string) => `PROJECT_PLAN_${projectId}`;
export const deliverableKey = (deliverableId: string) => `PLAN_DELIVERABLE_${deliverableId}`;

export const STATUS_META: Record<TPlanDeliverableStatus, { label: string; chip: string; bar: string }> = {
  completed: { label: "Completed", chip: "bg-success-subtle text-success-primary", bar: "bg-success-primary" },
  in_progress: { label: "In progress", chip: "bg-warning-subtle text-warning-primary", bar: "bg-warning-primary" },
  not_started: { label: "Not started", chip: "bg-layer-2 text-secondary", bar: "bg-layer-3" },
  pending: { label: "Pending", chip: "bg-accent-subtle text-accent-primary", bar: "bg-accent-primary" },
};

export const HEALTH_META: Record<TPlanHealth, { label: string; chip: string; dot: string }> = {
  on_track: { label: "On track", chip: "bg-success-subtle text-success-primary", dot: "bg-success-primary" },
  at_risk: { label: "At risk", chip: "bg-warning-subtle text-warning-primary", dot: "bg-warning-primary" },
  off_track: { label: "Off track", chip: "bg-danger-subtle text-danger-primary", dot: "bg-danger-primary" },
};

export const HEALTH_KEYS: TPlanHealth[] = ["on_track", "at_risk", "off_track"];

const STATUS_GROUP: Record<Exclude<TPlanDeliverableStatus, "pending">, TStateGroups> = {
  completed: "completed",
  in_progress: "started",
  not_started: "unstarted",
};

/** A deliverable's status as a pill with the work item state icon. */
export function StatusChip(props: { status: TPlanDeliverableStatus; className?: string }) {
  const meta = STATUS_META[props.status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border border-subtle px-2 py-0.5 text-12 whitespace-nowrap text-primary",
        props.className
      )}
    >
      {props.status === "pending" ? (
        <Clock className="size-3.5 text-accent-primary" />
      ) : (
        <StateGroupIcon stateGroup={STATUS_GROUP[props.status]} className="size-3.5" />
      )}
      {meta.label}
    </span>
  );
}

/** A small ring filled to a percentage. */
export function ProgressRing(props: { value: number; size?: number; className?: string }) {
  const { value, size = 16 } = props;
  const r = (size - 3) / 2;
  const length = 2 * Math.PI * r;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className={cn("-rotate-90", props.className)}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={2} className="stroke-layer-3" />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        strokeWidth={2}
        strokeLinecap="round"
        strokeDasharray={length}
        strokeDashoffset={length * (1 - Math.min(100, Math.max(0, value)) / 100)}
        className={value >= 100 ? "stroke-success-primary" : "stroke-warning-primary"}
      />
    </svg>
  );
}

export function HealthChip(props: { health: TPlanHealth; suffix?: string; className?: string }) {
  const meta = HEALTH_META[props.health];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-12 font-medium whitespace-nowrap",
        meta.chip,
        props.className
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", meta.dot)} />
      {meta.label}
      {props.suffix && <span className="font-normal opacity-80">· {props.suffix}</span>}
    </span>
  );
}

export function PlanProgress(props: { value: number; status?: TPlanDeliverableStatus; className?: string }) {
  const { value, status = "in_progress", className } = props;
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <div
        className="h-1.5 w-16 overflow-hidden rounded-full bg-layer-2"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={value}
      >
        <div className={cn("h-full rounded-full", STATUS_META[status].bar)} style={{ width: `${value}%` }} />
      </div>
      <span className="w-9 text-12 text-secondary tabular-nums">{value}%</span>
    </div>
  );
}

export const getPlanErrorMessage = (error: unknown) => {
  if (error && typeof error === "object") {
    const values = Object.values(error as Record<string, unknown>).flat();
    const message = values.find((value) => typeof value === "string");
    if (typeof message === "string") return message;
  }
  return "Something went wrong. Please try again.";
};

/** "Dec 6" (this year) or "Dec 6, 2027". */
export const shortDate = (value: string | null | undefined) => {
  if (!value) return "";
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  const sameYear = date.getFullYear() === new Date().getFullYear();
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric", ...(sameYear ? {} : { year: "numeric" }) });
};

export const usePlanParams = () => {
  const { workspaceSlug, projectId } = useParams();
  return { workspaceSlug: workspaceSlug?.toString() ?? "", projectId: projectId?.toString() ?? "" };
};

export const useMemberName = () => {
  const { getUserDetails } = useMember();
  return (userId: string | null | undefined) => (userId ? (getUserDetails(userId)?.display_name ?? "") : "");
};
