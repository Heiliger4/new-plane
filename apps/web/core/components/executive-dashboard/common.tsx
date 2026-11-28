import type { ReactNode } from "react";
import { AlertTriangle } from "lucide-react";
// plane imports
import type {
  IDashboardStats,
  TDashboardItemKind,
  TDashboardProjectStatus,
  TDashboardSprintStatus,
} from "@plane/types";
import { Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { MemberPictureButton } from "@/components/core/profile-picture-viewer";
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";

/** "80%", or "No data" when there is nothing to measure (never shown as 0%). */
export const formatCompletion = (value: number | null | undefined) =>
  value === null || value === undefined ? "No data" : `${Math.round(value)}%`;

export const PROJECT_STATUS: Record<TDashboardProjectStatus, { label: string; className: string; hint: string }> = {
  in_progress: {
    label: "In progress",
    className: "bg-accent-subtle text-accent-primary",
    hint: "Work is under way",
  },
  completed: { label: "Completed", className: "bg-success-subtle text-success-primary", hint: "All work is done" },
  not_started: { label: "Not started", className: "bg-layer-1 text-tertiary", hint: "No work done or under way yet" },
};

export const SPRINT_STATUS: Record<TDashboardSprintStatus, { label: string; className: string }> = {
  current: { label: "In progress", className: "bg-accent-subtle text-accent-primary" },
  upcoming: { label: "Upcoming", className: "bg-warning-subtle text-warning-primary" },
  completed: { label: "Completed", className: "bg-success-subtle text-success-primary" },
  draft: { label: "Draft", className: "bg-layer-1 text-tertiary" },
};

const MODULE_STATUS_LABELS: Record<string, string> = {
  backlog: "Backlog",
  planned: "Planned",
  "in-progress": "In progress",
  paused: "Paused",
  completed: "Completed",
  cancelled: "Cancelled",
};

export const moduleStatusLabel = (status: string) => MODULE_STATUS_LABELS[status] ?? status;

/** A person's picture; a click shows it enlarged (with their name and, if given, their role as `subtitle`). */
export function MemberPicture(props: { memberId: string; size?: "sm" | "md" | "base" | "lg"; subtitle?: string }) {
  const { memberId, size, subtitle } = props;
  return (
    <MemberPictureButton memberId={memberId} subtitle={subtitle}>
      <ButtonAvatars showTooltip={false} userIds={memberId} size={size} />
    </MemberPictureButton>
  );
}

export function Pill(props: { className: string; children: ReactNode; title?: string }) {
  return (
    <span
      title={props.title}
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-11 font-medium whitespace-nowrap",
        props.className
      )}
    >
      {props.children}
    </span>
  );
}

/** Thin completion bar with the percentage, or "No data". */
export function CompletionBar(props: { stats: IDashboardStats; size?: "sm" | "md" }) {
  const { stats, size = "md" } = props;
  const value = stats.completion;
  return (
    <div className="flex items-center gap-2">
      <div className={cn("flex-1 overflow-hidden rounded-full bg-layer-1", size === "sm" ? "h-1.5" : "h-2")}>
        {value !== null && (
          <div
            className={cn("h-full rounded-full", value >= 100 ? "bg-success-primary" : "bg-accent-primary")}
            style={{ width: `${Math.min(100, value)}%` }}
          />
        )}
      </div>
      <span className={cn("w-14 text-right font-medium text-primary", size === "sm" ? "text-11" : "text-12")}>
        {formatCompletion(value)}
      </span>
    </div>
  );
}

/** Overdue / blocked work, shown quietly as "needs attention" rather than as a status. */
export function RiskBadges(props: { stats: IDashboardStats }) {
  const { stats } = props;
  if (!stats.overdue && !stats.blocked) return null;
  const parts = [
    stats.overdue ? `${stats.overdue} overdue` : null,
    stats.blocked ? `${stats.blocked} blocked` : null,
  ].filter(Boolean);
  return (
    <span className="inline-flex items-center gap-1 text-11 text-warning-primary" title="Needs attention">
      <AlertTriangle className="h-3 w-3" />
      {parts.join(" · ")}
    </span>
  );
}

/** A progress ring for headline figures. */
export function ProgressRing(props: { value: number | null; size?: number; stroke?: number; label?: string }) {
  const { value, size = 120, stroke = 10, label } = props;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const fraction = value === null ? 0 : Math.min(100, value) / 100;
  return (
    <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          strokeWidth={stroke}
          fill="none"
          stroke="var(--border-color-subtle)"
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          strokeWidth={stroke}
          fill="none"
          stroke="var(--bg-accent-primary)"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - fraction)}
          className="transition-[stroke-dashoffset] duration-700"
        />
      </svg>
      <span className="absolute inset-0 flex flex-col items-center justify-center">
        <span className={cn("font-semibold text-primary", size >= 100 ? "text-24" : "text-13")}>
          {value === null ? "-" : formatCompletion(value)}
        </span>
        {label && <span className="text-11 text-tertiary">{label}</span>}
      </span>
    </div>
  );
}

export function StatTile(props: {
  label: string;
  value: ReactNode;
  hint?: string;
  tone?: "danger" | "warning";
  selected?: boolean;
  onClick?: () => void;
}) {
  const { label, value, hint, tone, selected, onClick } = props;
  const content = (
    <>
      <p className="text-11 tracking-wide text-tertiary uppercase">{label}</p>
      <p
        className={cn("mt-1 text-20 font-semibold text-primary", {
          "text-danger-primary": tone === "danger",
          "text-warning-primary": tone === "warning",
        })}
      >
        {value}
      </p>
      {hint && <p className="text-11 text-tertiary">{hint}</p>}
    </>
  );
  const className = "rounded-lg border border-subtle bg-surface-1 px-4 py-3";
  if (!onClick) return <div className={className}>{content}</div>;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={cn(className, "text-left transition-colors hover:border-strong", {
        "border-accent-strong ring-1 ring-accent-strong": selected,
      })}
    >
      {content}
    </button>
  );
}

/** A stat card that narrows the project's Teamspaces section to that kind of work. */
export type TDashboardStatFilter = TDashboardItemKind;

export const STAT_FILTER_LABEL: Record<TDashboardStatFilter, string> = {
  completed: "completed",
  in_progress: "in progress",
  not_started: "not started",
  overdue: "overdue",
  blocked: "blocked",
  unassigned: "unassigned",
};

export function StatsTiles(props: {
  stats: IDashboardStats;
  unassigned?: number;
  filter?: TDashboardStatFilter | null;
  onFilterChange?: (filter: TDashboardStatFilter | null) => void;
}) {
  const { stats, unassigned, filter, onFilterChange } = props;
  const withUnassigned = unassigned !== undefined;
  // only clickable when there is something to filter; the selected card (or Total) clears the filter
  const select = (key: TDashboardStatFilter) =>
    onFilterChange ? () => onFilterChange(filter === key ? null : key) : undefined;
  return (
    <div
      className={cn(
        "grid grid-cols-2 gap-3",
        withUnassigned ? "sm:grid-cols-4 xl:grid-cols-7" : "md:grid-cols-3 xl:grid-cols-6"
      )}
    >
      <StatTile
        label="Total"
        value={stats.total}
        hint={stats.cancelled ? `${stats.cancelled} cancelled not counted` : undefined}
        selected={onFilterChange ? !filter : undefined}
        onClick={onFilterChange ? () => onFilterChange(null) : undefined}
      />
      <StatTile
        label="Completed"
        value={stats.completed}
        hint={formatCompletion(stats.completion)}
        selected={filter === "completed"}
        onClick={select("completed")}
      />
      <StatTile
        label="In progress"
        value={stats.in_progress}
        selected={filter === "in_progress"}
        onClick={select("in_progress")}
      />
      <StatTile
        label="Not started"
        value={stats.not_started}
        selected={filter === "not_started"}
        onClick={select("not_started")}
      />
      <StatTile
        label="Overdue"
        value={stats.overdue}
        tone={stats.overdue ? "danger" : undefined}
        selected={filter === "overdue"}
        onClick={select("overdue")}
      />
      <StatTile
        label="Blocked"
        value={stats.blocked}
        tone={stats.blocked ? "warning" : undefined}
        selected={filter === "blocked"}
        onClick={select("blocked")}
      />
      {withUnassigned && (
        <StatTile
          label="Unassigned"
          value={unassigned}
          selected={filter === "unassigned"}
          onClick={select("unassigned")}
        />
      )}
    </div>
  );
}

export function LoadingBlock() {
  return (
    <Loader className="space-y-3">
      <Loader.Item height="80px" />
      <Loader.Item height="160px" />
      <Loader.Item height="160px" />
    </Loader>
  );
}

export function ErrorBlock(props: { message?: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-subtle px-4 py-10 text-center">
      <AlertTriangle className="h-5 w-5 text-danger-primary" />
      <p className="text-13 text-secondary">{props.message ?? "This couldn't be loaded."}</p>
      {props.onRetry && (
        <button
          type="button"
          onClick={props.onRetry}
          className="text-12 font-medium text-accent-primary hover:underline"
        >
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyBlock(props: { title: string; description?: string }) {
  return (
    <div className="rounded-lg border border-dashed border-subtle px-4 py-10 text-center">
      <p className="text-14 font-medium text-primary">{props.title}</p>
      {props.description && <p className="mt-1 text-13 text-tertiary">{props.description}</p>}
    </div>
  );
}

/** Pull the API's error message, if any. */
export const errorMessage = (error: unknown): string | undefined =>
  error && typeof error === "object" && typeof (error as { error?: unknown }).error === "string"
    ? (error as { error: string }).error
    : undefined;
