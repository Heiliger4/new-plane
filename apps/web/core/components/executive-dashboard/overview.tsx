import { useState } from "react";
import type { ReactNode } from "react";
import { observer } from "mobx-react";
import { sortBy } from "lodash-es";
import useSWR from "swr";
import { AlertOctagon, AlertTriangle, ArrowRight, BarChart3, CheckCircle2, Info, Users } from "lucide-react";
// plane imports
import { Logo } from "@plane/propel/emoji-icon-picker";
import type { IDashboardPerson, IDashboardProjectCard, IDashboardSprint } from "@plane/types";
import { cn, renderFormattedDate } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { executiveDashboardService } from "@/services/executive-dashboard.service";
// local imports
import {
  EmptyBlock,
  ErrorBlock,
  LoadingBlock,
  PROJECT_STATUS,
  Pill,
  ProgressRing,
  errorMessage,
  formatCompletion,
} from "./common";
import { PACE, attentionItems, daysLeft, sprintPace } from "./insights";
import { OrganizationOverview } from "./organization-cards";
import type { TAttentionTarget } from "./insights";
import type { TSummarySection } from "./summary-cards";
import { DashboardSummaryCards } from "./summary-cards";

function Panel(props: {
  title: string;
  icon: typeof Users;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const { title, icon: Icon, action, children, className } = props;
  return (
    // min-w-0: in the dashboard's grid a panel keeps to its column on a phone; wide content scrolls inside it
    <section className={cn("flex min-w-0 flex-col rounded-xl border border-subtle bg-surface-1", className)}>
      <div className="flex items-center justify-between gap-2 border-b border-subtle px-5 py-3.5">
        <h2 className="flex items-center gap-2 text-14 font-semibold text-primary">
          <Icon className="h-4 w-4 text-accent-primary" /> {title}
        </h2>
        {action}
      </div>
      <div className="min-w-0 flex-1 p-5">{children}</div>
    </section>
  );
}

// ---------------------------------------------------------------- headline

function Kpi(props: { label: string; value: ReactNode; detail?: string; tone?: "warning" }) {
  return (
    <div className="space-y-1">
      <p className="text-11 font-medium tracking-wide text-tertiary uppercase">{props.label}</p>
      <p
        className={cn(
          "text-24 leading-7 font-semibold",
          props.tone === "warning" ? "text-warning-primary" : "text-primary"
        )}
      >
        {props.value}
      </p>
      {props.detail && <p className="text-12 text-tertiary">{props.detail}</p>}
    </div>
  );
}

const Headline = observer(function Headline(props: {
  projects: IDashboardProjectCard[];
  people: IDashboardPerson[];
  attention: number;
  pendingInvites: number;
}) {
  const { projects, people, attention, pendingInvites } = props;
  // everyone with an active account in the workspace (bots aren't listed)
  const {
    workspace: { workspaceMemberIds, getWorkspaceMemberDetails },
  } = useMember();
  const registered = (workspaceMemberIds ?? []).filter(
    (memberId) => getWorkspaceMemberDetails(memberId)?.is_active !== false
  ).length;
  const total = projects.reduce((sum, project) => sum + project.stats.total, 0);
  const completed = projects.reduce((sum, project) => sum + project.stats.completed, 0);
  const sprintsDone = projects.reduce((sum, project) => sum + project.sprints_delivered.completed, 0);
  const sprintsTotal = projects.reduce((sum, project) => sum + project.sprints_delivered.total, 0);
  const active = projects.filter((project) => project.status === "in_progress").length;
  const contributors = people.filter((person) => person.stats.remaining > 0).length;
  const overall = total ? (completed / total) * 100 : null;
  const verdict =
    attention === 0
      ? "Everything is on track."
      : `${attention} thing${attention === 1 ? "" : "s"} need${attention === 1 ? "s" : ""} your attention.`;

  return (
    <section className="relative overflow-hidden rounded-xl border border-subtle bg-gradient-to-br from-accent-subtle/70 via-surface-1 to-surface-1 p-6">
      <div className="pointer-events-none absolute -top-28 -right-20 h-72 w-72 rounded-full bg-accent-subtle opacity-50 blur-3xl" />
      <div className="relative grid grid-cols-1 items-center gap-8 xl:grid-cols-[auto_1fr_auto]">
        <ProgressRing value={overall} size={128} stroke={11} label="delivered" />
        <div className="space-y-2">
          <p className="text-12 font-medium tracking-wide text-accent-primary uppercase">
            Portfolio · {renderFormattedDate(new Date())}
          </p>
          <h1 className="text-24 leading-8 font-semibold text-primary">
            {completed.toLocaleString()} of {total.toLocaleString()} work items delivered across {projects.length}{" "}
            project
            {projects.length === 1 ? "" : "s"}.
          </h1>
          <p className={cn("text-14", attention ? "text-warning-primary" : "text-success-primary")}>{verdict}</p>
        </div>
        <div className="grid grid-cols-2 gap-x-10 gap-y-5 sm:grid-cols-3">
          {/* the label says it all: no line of explanation under each number */}
          <Kpi label="Active projects" value={`${active} / ${projects.length}`} />
          <Kpi label="Sprints delivered" value={`${sprintsDone} / ${sprintsTotal}`} />
          <Kpi label="Registered people" value={registered} />
          <Kpi label="Contributors" value={contributors} />
          <Kpi label="Needs attention" value={attention} tone={attention ? "warning" : undefined} />
          <Kpi label="Pending invites" value={pendingInvites} />
        </div>
      </div>
    </section>
  );
});

// ---------------------------------------------------------------- attention

/** How many items the card shows before "Show all". */
const ATTENTION_PREVIEW = 7;

const SEVERITY = {
  high: { icon: AlertOctagon, className: "text-danger-primary bg-danger-subtle" },
  medium: { icon: AlertTriangle, className: "text-warning-primary bg-warning-subtle" },
  low: { icon: Info, className: "text-tertiary bg-layer-1" },
};

function AttentionList(props: {
  items: ReturnType<typeof attentionItems>;
  onOpen: (target: TAttentionTarget) => void;
}) {
  const { items, onOpen } = props;
  const [isShowingAll, setIsShowingAll] = useState(false);
  if (items.length === 0)
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 py-6 text-center">
        <CheckCircle2 className="h-8 w-8 text-success-primary" />
        <p className="text-14 font-medium text-primary">All clear</p>
        <p className="text-12 text-tertiary">No overdue, blocked or slipping work right now.</p>
      </div>
    );
  return (
    <ul className="-my-1 space-y-1">
      {(isShowingAll ? items : items.slice(0, ATTENTION_PREVIEW)).map((item) => {
        const { icon: Icon, className } = SEVERITY[item.severity];
        return (
          <li key={item.key}>
            <button
              type="button"
              onClick={() => onOpen(item.target)}
              className="group flex w-full items-start gap-3 rounded-lg px-2 py-2 text-left hover:bg-layer-1"
            >
              <span className={cn("mt-0.5 grid h-7 w-7 flex-shrink-0 place-items-center rounded-md", className)}>
                <Icon className="h-3.5 w-3.5" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-13 font-medium text-primary">{item.title}</span>
                <span className="block truncate text-12 text-tertiary">{item.detail}</span>
              </span>
              <ArrowRight className="mt-1.5 h-3.5 w-3.5 text-tertiary opacity-0 group-hover:opacity-100" />
            </button>
          </li>
        );
      })}
      {items.length > ATTENTION_PREVIEW && (
        <li>
          <button
            type="button"
            onClick={() => setIsShowingAll((showing) => !showing)}
            aria-expanded={isShowingAll}
            className="rounded-md px-2 pt-1 text-12 font-medium text-accent-primary hover:underline"
          >
            {isShowingAll ? "Show fewer" : `Show all ${items.length} (+${items.length - ATTENTION_PREVIEW} more)`}
          </button>
        </li>
      )}
    </ul>
  );
}

// ---------------------------------------------------------------- projects

function SprintCell(props: { project: IDashboardProjectCard }) {
  const sprint: IDashboardSprint | null = props.project.current_sprint;
  if (!sprint) {
    const next = props.project.next_sprint;
    return (
      <span className="text-12 text-tertiary">
        {next
          ? `Next: ${next.name}${next.start_date ? `, starts ${renderFormattedDate(next.start_date)}` : ""}`
          : "No active sprint"}
      </span>
    );
  }
  const pace = PACE[sprintPace(sprint)];
  const left = daysLeft(sprint);
  return (
    <span className="flex flex-col gap-1">
      <span className="flex items-center gap-2">
        <span className="truncate text-13 text-primary">{sprint.name}</span>
        <Pill className={pace.className}>{pace.label}</Pill>
      </span>
      <span className="text-11 text-tertiary">
        {formatCompletion(sprint.stats.completion)} done
        {left !== null ? ` · ${left > 0 ? `${left} day${left === 1 ? "" : "s"} left` : "ends today"}` : ""}
      </span>
    </span>
  );
}

export function ProjectsTable(props: { projects: IDashboardProjectCard[]; onOpenProject: (id: string) => void }) {
  const { projects, onOpenProject } = props;
  const order = { in_progress: 0, not_started: 1, completed: 2 };
  const rows = sortBy(projects, [(project) => order[project.status], (project) => -(project.stats.completion ?? -1)]);
  const maxVelocity = Math.max(1, ...projects.map((project) => project.delivery.velocity ?? 0));

  return (
    <div className="-mx-5 -my-5 overflow-x-auto">
      <table className="w-full min-w-[980px] text-13">
        <thead className="text-left text-11 tracking-wide whitespace-nowrap text-tertiary uppercase">
          <tr className="border-b border-subtle">
            <th className="px-5 py-3 font-medium">Project</th>
            <th className="w-64 px-3 py-3 font-medium">Delivered</th>
            <th className="px-3 py-3 font-medium">Current sprint</th>
            <th className="px-3 py-3 font-medium" title="Finished sprints of all scheduled">
              Sprints
            </th>
            <th className="px-3 py-3 font-medium" title="Work items completed per finished sprint">
              Velocity
            </th>
            <th className="px-3 py-3 font-medium">Attention</th>
            <th className="px-3 py-3 font-medium">Team</th>
            <th className="w-10 px-3 py-3" />
          </tr>
        </thead>
        <tbody className="divide-y divide-subtle">
          {rows.map((project) => {
            const status = PROJECT_STATUS[project.status];
            const attention = project.stats.overdue + project.stats.blocked;
            return (
              <tr
                key={project.id}
                onClick={() => onOpenProject(project.id)}
                className="group cursor-pointer transition-colors hover:bg-layer-1/50"
              >
                <td className="px-5 py-4">
                  <span className="flex items-center gap-3">
                    <span className="grid h-9 w-9 flex-shrink-0 place-items-center rounded-lg bg-layer-1">
                      <Logo logo={project.logo_props as never} size={18} />
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate text-14 font-semibold text-primary">{project.name}</span>
                      <Pill className={status.className}>{status.label}</Pill>
                    </span>
                  </span>
                </td>
                <td className="px-3 py-4">
                  <span className="flex flex-col gap-1.5">
                    <span className="flex items-baseline justify-between gap-2">
                      <span className="text-16 font-semibold text-primary">
                        {formatCompletion(project.stats.completion)}
                      </span>
                      <span className="text-11 text-tertiary">
                        {project.stats.completed} / {project.stats.total} items
                      </span>
                    </span>
                    <span className="h-1.5 w-full overflow-hidden rounded-full bg-layer-1">
                      <span
                        className={cn(
                          "block h-full rounded-full",
                          (project.stats.completion ?? 0) >= 100 ? "bg-success-primary" : "bg-accent-primary"
                        )}
                        style={{ width: `${Math.min(100, project.stats.completion ?? 0)}%` }}
                      />
                    </span>
                  </span>
                </td>
                <td className="px-3 py-4">
                  <SprintCell project={project} />
                </td>
                <td className="px-3 py-4 whitespace-nowrap text-primary">
                  {project.sprints_delivered.total ? (
                    <>
                      <span className="font-semibold">{project.sprints_delivered.completed}</span>
                      <span className="text-tertiary"> / {project.sprints_delivered.total}</span>
                    </>
                  ) : (
                    <span className="text-12 text-tertiary">None</span>
                  )}
                </td>
                <td className="px-3 py-4 whitespace-nowrap">
                  {project.delivery.velocity === null ? (
                    <span className="text-12 text-tertiary">No data</span>
                  ) : (
                    <span className="flex items-center gap-2">
                      <span className="h-1.5 w-12 overflow-hidden rounded-full bg-layer-1">
                        <span
                          className="block h-full rounded-full bg-accent-primary"
                          style={{ width: `${(project.delivery.velocity / maxVelocity) * 100}%` }}
                        />
                      </span>
                      <span className="text-primary">{project.delivery.velocity}</span>
                      <span className="text-11 text-tertiary">/ sprint</span>
                    </span>
                  )}
                </td>
                <td className="px-3 py-4 whitespace-nowrap">
                  {attention ? (
                    <span className="text-12 text-warning-primary">
                      {[
                        project.stats.overdue ? `${project.stats.overdue} overdue` : null,
                        project.stats.blocked ? `${project.stats.blocked} blocked` : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  ) : (
                    <span className="flex items-center gap-1 text-12 text-success-primary">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Clear
                    </span>
                  )}
                </td>
                <td className="px-3 py-4 text-12 whitespace-nowrap text-secondary">
                  {project.people_count} people
                  {project.teamspace_count
                    ? ` · ${project.teamspace_count} teamspace${project.teamspace_count === 1 ? "" : "s"}`
                    : ""}
                </td>
                <td className="px-3 py-4">
                  <ArrowRight className="h-4 w-4 text-tertiary transition-transform group-hover:translate-x-0.5 group-hover:text-primary" />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ---------------------------------------------------------------- status chart

const SEGMENTS = [
  { key: "completed", label: "Completed" },
  { key: "in_progress", label: "In progress" },
  { key: "not_started", label: "Not started" },
] as const;

const SEGMENT_COLORS: Record<(typeof SEGMENTS)[number]["key"], string> = {
  completed: "var(--bg-success-primary, #10b981)",
  in_progress: "var(--bg-accent-primary)",
  not_started: "var(--border-color-strong, #6b7280)",
};

/** Portfolio-wide split of work as a donut. */
function StatusDonut(props: { values: { key: (typeof SEGMENTS)[number]["key"]; label: string; value: number }[] }) {
  const size = 180;
  const stroke = 22;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const total = props.values.reduce((sum, item) => sum + item.value, 0);
  let offset = 0;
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
        {total > 0 &&
          props.values.map((item) => {
            const length = (item.value / total) * circumference;
            const dash = (
              <circle
                key={item.key}
                cx={size / 2}
                cy={size / 2}
                r={radius}
                strokeWidth={stroke}
                fill="none"
                stroke={SEGMENT_COLORS[item.key]}
                strokeDasharray={`${Math.max(0, length - 2)} ${circumference}`}
                strokeDashoffset={-offset}
              >
                <title>{`${item.label}: ${item.value}`}</title>
              </circle>
            );
            offset += length;
            return dash;
          })}
      </svg>
      <span className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-24 font-semibold text-primary">{total}</span>
        <span className="text-11 text-tertiary">work items</span>
      </span>
    </div>
  );
}

/**
 * Portfolio status: a donut of all work by state, and a stacked column per project (every project, even
 * ones without work yet) sized by its amount of work.
 */
function ProjectStatusChart(props: { projects: IDashboardProjectCard[]; onOpenProject: (id: string) => void }) {
  const { projects, onOpenProject } = props;
  const totals = SEGMENTS.map((segment) => ({
    ...segment,
    value: projects.reduce((sum, project) => sum + project.stats[segment.key], 0),
  }));
  const grand = totals.reduce((sum, item) => sum + item.value, 0);
  const max = Math.max(1, ...projects.map((project) => project.stats.total));
  const chartHeight = 200;

  return (
    <div className="grid min-w-0 grid-cols-1 items-center gap-8 2xl:grid-cols-[auto_1fr]">
      {/* on a phone the legend goes under the ring: side by side they are wider than the screen */}
      <div className="flex min-w-0 flex-col items-center gap-6 sm:flex-row">
        <StatusDonut values={totals} />
        <ul className="w-full space-y-3 sm:w-auto">
          {totals.map((segment) => (
            <li key={segment.key} className="flex items-center gap-2.5">
              <span
                className="h-3 w-3 flex-shrink-0 rounded-sm"
                style={{ backgroundColor: SEGMENT_COLORS[segment.key] }}
              />
              <span className="min-w-0 flex-1 text-13 text-secondary sm:w-24 sm:flex-none">{segment.label}</span>
              <span className="w-10 text-right text-14 font-semibold text-primary">{segment.value}</span>
              <span className="w-12 text-right text-12 text-tertiary">
                {grand ? `${Math.round((segment.value / grand) * 100)}%` : "-"}
              </span>
            </li>
          ))}
        </ul>
      </div>

      <div className="flex items-end gap-4 overflow-x-auto pb-1" style={{ minHeight: chartHeight + 56 }}>
        {projects.map((project) => {
          const height = (project.stats.total / max) * chartHeight;
          return (
            <button
              key={project.id}
              type="button"
              onClick={() => onOpenProject(project.id)}
              className="group flex min-w-20 flex-1 flex-col items-center gap-2"
              title={`${project.name}: ${project.stats.completed} completed, ${project.stats.in_progress} in progress, ${project.stats.not_started} not started`}
            >
              <span className="text-12 font-semibold text-primary">
                {project.stats.total ? formatCompletion(project.stats.completion) : ""}
              </span>
              {project.stats.total ? (
                <span
                  className="flex w-full max-w-16 flex-col-reverse overflow-hidden rounded-lg transition-transform group-hover:scale-[1.03]"
                  style={{ height: Math.max(12, height) }}
                >
                  {SEGMENTS.map((segment) => {
                    const value = project.stats[segment.key];
                    if (!value) return null;
                    return (
                      <span
                        key={segment.key}
                        className="flex w-full items-center justify-center text-11 font-medium text-white/90"
                        style={{
                          height: `${(value / project.stats.total) * 100}%`,
                          backgroundColor: SEGMENT_COLORS[segment.key],
                        }}
                      >
                        {(value / project.stats.total) * Math.max(12, height) >= 18 ? value : ""}
                      </span>
                    );
                  })}
                </span>
              ) : (
                <span
                  className="grid w-full max-w-16 place-items-center rounded-lg border border-dashed border-subtle text-center text-10 text-tertiary"
                  style={{ height: 56 }}
                >
                  No work yet
                </span>
              )}
              <span className="w-full truncate text-center text-12 text-secondary group-hover:text-primary">
                {project.name}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- page

export const DashboardOverview = observer(function DashboardOverview(props: {
  workspaceSlug: string;
  onOpenProject: (projectId: string) => void;
  onOpenAttention: (target: TAttentionTarget) => void;
  onOpenSection: (section: TSummarySection) => void;
}) {
  const { workspaceSlug, onOpenProject, onOpenAttention, onOpenSection } = props;
  const { getUserDetails } = useMember();
  const {
    data: projectData,
    error,
    mutate,
  } = useSWR(`DASHBOARD_PROJECTS_${workspaceSlug}`, () => executiveDashboardService.getProjects(workspaceSlug));
  const { data: peopleData } = useSWR(`DASHBOARD_PEOPLE_${workspaceSlug}`, () =>
    executiveDashboardService.getPeople(workspaceSlug)
  );

  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!projectData) return <LoadingBlock />;
  if (projectData.projects.length === 0)
    return <EmptyBlock title="No projects to show" description="You aren't a member of any active project yet." />;

  const projects = projectData.projects;
  const people = peopleData?.people ?? [];
  const attention = attentionItems(projects, people, (id) => getUserDetails(id)?.display_name ?? "Someone");
  const urgent = attention.filter((item) => item.severity !== "low").length;

  return (
    <div className="space-y-6">
      <Headline
        projects={projects}
        people={people}
        attention={urgent}
        pendingInvites={projectData.pending_invites ?? 0}
      />

      <DashboardSummaryCards
        workspaceSlug={workspaceSlug}
        projects={projects}
        teamspaceCount={projectData.teamspace_count}
        people={people}
        onOpen={onOpenSection}
      />

      <OrganizationOverview workspaceSlug={workspaceSlug} />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        <Panel title="Needs your attention" icon={AlertTriangle} className="xl:col-span-2">
          <AttentionList items={attention} onOpen={onOpenAttention} />
        </Panel>
        <Panel title="Project status" icon={BarChart3} className="xl:col-span-3">
          <ProjectStatusChart projects={projects} onOpenProject={onOpenProject} />
        </Panel>
      </div>

      <Panel
        title="Projects"
        icon={CheckCircle2}
        action={<span className="text-12 text-tertiary">Click a project for sprints, modules and teamspaces</span>}
      >
        <ProjectsTable projects={projects} onOpenProject={onOpenProject} />
      </Panel>
    </div>
  );
});

/** The Projects section on a page of its own, opened from the Projects card. */
export const DashboardProjectsPage = observer(function DashboardProjectsPage(props: {
  workspaceSlug: string;
  onOpenProject: (projectId: string) => void;
}) {
  const { workspaceSlug, onOpenProject } = props;
  const { data, error, mutate } = useSWR(`DASHBOARD_PROJECTS_${workspaceSlug}`, () =>
    executiveDashboardService.getProjects(workspaceSlug)
  );
  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;
  if (data.projects.length === 0)
    return <EmptyBlock title="No projects to show" description="You aren't a member of any active project yet." />;
  return (
    <Panel
      title="Projects"
      icon={CheckCircle2}
      action={<span className="text-12 text-tertiary">Click a project for sprints, modules and teamspaces</span>}
    >
      <ProjectsTable projects={data.projects} onOpenProject={onOpenProject} />
    </Panel>
  );
});
