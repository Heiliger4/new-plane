import type { ReactNode } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import type { IDashboardPerson, IDashboardProjectCard } from "@plane/types";
import { cn } from "@plane/utils";
// services
import { executiveDashboardService } from "@/services/executive-dashboard.service";
// local imports
import { formatCompletion } from "./common";

export type TSummarySection = "projects" | "overdue" | "on-hold";

type TRow = { label: string; value: number; color: string; valueClassName?: string };

/**
 * One summary card: a label, a big number, a bar split in proportion to its three rows, the rows, summary lines and a
 * "View …" link. The whole card opens its page.
 */
function SummaryCard(props: {
  label: string;
  value: ReactNode;
  extra?: string;
  caption: string;
  rows: TRow[];
  summary: { label: string; value: ReactNode }[];
  link: string;
  danger?: boolean;
  onClick: () => void;
}) {
  const { label, value, extra, caption, rows, summary, link, danger, onClick } = props;
  const total = rows.reduce((sum, row) => sum + row.value, 0);
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "group flex flex-col rounded-xl border bg-surface-1 p-5 text-left transition-colors hover:bg-layer-1/40",
        danger ? "border-danger-strong/60" : "border-subtle"
      )}
    >
      <span
        className={cn("tracking-wider text-12 font-medium uppercase", danger ? "text-danger-primary" : "text-tertiary")}
      >
        {label}
      </span>
      <span className="mt-2 flex items-baseline gap-2">
        <span className={cn("text-32 leading-10 font-semibold", danger ? "text-danger-primary" : "text-primary")}>
          {value}
        </span>
        {extra && <span className="text-16 text-tertiary">· {extra}</span>}
      </span>
      <span className="text-13 text-secondary">{caption}</span>
      <span className="mt-4 flex h-1.5 w-full gap-1">
        {total ? (
          rows
            .filter((row) => row.value)
            .map((row) => (
              <span
                key={row.label}
                className="h-full rounded-full"
                style={{ flexGrow: row.value, backgroundColor: row.color }}
              />
            ))
        ) : (
          <span className="h-full w-full rounded-full bg-layer-1" />
        )}
      </span>
      <span className="mt-4 space-y-2.5">
        {rows.map((row) => (
          <span key={row.label} className="flex items-center justify-between text-13">
            <span className="text-secondary">{row.label}</span>
            <span className={cn("font-medium", row.value ? (row.valueClassName ?? "text-primary") : "text-tertiary")}>
              {row.value}
            </span>
          </span>
        ))}
      </span>
      <span className="mt-4 space-y-2.5 border-t border-subtle pt-4">
        {summary.map((line) => (
          <span key={line.label} className="flex items-center justify-between text-13">
            <span className="text-secondary">{line.label}</span>
            <span className="font-medium text-primary">{line.value}</span>
          </span>
        ))}
      </span>
      <span
        className={cn(
          "mt-auto border-t border-subtle pt-4 text-13 font-medium group-hover:underline",
          danger ? "text-danger-primary" : "text-accent-primary"
        )}
      >
        {link}
      </span>
    </button>
  );
}

const PROJECT_COLORS = {
  in_progress: "var(--bg-accent-primary)",
  not_started: "var(--border-color-strong, #6b7280)",
  completed: "var(--bg-success-primary, #10b981)",
};
const OVERDUE_COLORS = ["#F08A8A", "#E5484D", "#A1282C"];
const ON_HOLD_COLORS = ["#F5A623", "#8B7CF6", "#B8B8B0"];

/** The Projects & people, Overdue and On hold cards, in one row under the headline. */
export const DashboardSummaryCards = observer(function DashboardSummaryCards(props: {
  workspaceSlug: string;
  projects: IDashboardProjectCard[];
  teamspaceCount: number;
  people: IDashboardPerson[];
  onOpen: (section: TSummarySection) => void;
}) {
  const { workspaceSlug, projects, teamspaceCount, people, onOpen } = props;
  const { data: overdue } = useSWR(`DASHBOARD_OVERDUE_${workspaceSlug}`, () =>
    executiveDashboardService.getOverdue(workspaceSlug)
  );
  const { data: onHold } = useSWR(`DASHBOARD_ON_HOLD_${workspaceSlug}`, () =>
    executiveDashboardService.getOnHold(workspaceSlug)
  );

  const byStatus = (status: IDashboardProjectCard["status"]) =>
    projects.filter((project) => project.status === status).length;
  const completions = projects.flatMap((project) =>
    project.stats.completion === null ? [] : [project.stats.completion]
  );
  const averageCompletion = completions.length
    ? completions.reduce((sum, value) => sum + value, 0) / completions.length
    : null;
  // the People page's rule: in a project and with open work (neither idle nor without a project)
  const working = people.filter((person) => person.projects.length > 0 && person.stats.remaining > 0).length;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <SummaryCard
        label="Projects & people"
        value={projects.length}
        extra={`${people.length} ${people.length === 1 ? "person" : "people"}`}
        caption={`active projects, ${teamspaceCount} teamspace${teamspaceCount === 1 ? "" : "s"}`}
        rows={[
          {
            label: "In progress",
            value: byStatus("in_progress"),
            color: PROJECT_COLORS.in_progress,
            valueClassName: "text-accent-primary",
          },
          { label: "Not started", value: byStatus("not_started"), color: PROJECT_COLORS.not_started },
          {
            label: "Completed",
            value: byStatus("completed"),
            color: PROJECT_COLORS.completed,
            valueClassName: "text-success-primary",
          },
        ]}
        summary={[
          { label: "Avg completion", value: formatCompletion(averageCompletion) },
          {
            label: "People working now",
            value: (
              <>
                <span className="text-accent-primary">{working}</span>
                <span className="text-tertiary"> / {people.length}</span>
              </>
            ),
          },
        ]}
        link="View projects & people"
        onClick={() => onOpen("projects")}
      />
      <SummaryCard
        danger
        label="Overdue"
        value={overdue?.total ?? "–"}
        caption="work items past due"
        rows={[
          { label: "Under a week late", value: overdue?.buckets.under_week ?? 0, color: OVERDUE_COLORS[0] },
          {
            label: "1 to 4 weeks late",
            value: overdue?.buckets.weeks ?? 0,
            color: OVERDUE_COLORS[1],
            valueClassName: "text-danger-primary",
          },
          {
            label: "Over a month late",
            value: overdue?.buckets.over_month ?? 0,
            color: OVERDUE_COLORS[2],
            valueClassName: "text-danger-primary",
          },
        ]}
        summary={[{ label: "Projects affected", value: overdue?.projects.length ?? "–" }]}
        link="View overdue items"
        onClick={() => onOpen("overdue")}
      />
      <SummaryCard
        label="On hold"
        value={onHold?.total ?? "–"}
        caption="work items on hold"
        rows={[
          {
            label: "Internal",
            value: onHold?.counts.internal_on_hold ?? 0,
            color: ON_HOLD_COLORS[0],
            valueClassName: "text-warning-primary",
          },
          { label: "Third party", value: onHold?.counts.third_party_on_hold ?? 0, color: ON_HOLD_COLORS[1] },
          { label: "Parked", value: onHold?.counts.parked ?? 0, color: ON_HOLD_COLORS[2] },
        ]}
        summary={[{ label: "Projects affected", value: onHold?.projects.length ?? "–" }]}
        link="View on hold"
        onClick={() => onOpen("on-hold")}
      />
    </div>
  );
});
