import { useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ArrowRight, ChevronRight, Network, Users } from "lucide-react";
// plane imports
import type {
  IDashboardBreakdown,
  IDashboardLead,
  IDashboardModule,
  IDashboardSprint,
  IDashboardWorkItem,
} from "@plane/types";
import { cn, renderFormattedDate } from "@plane/utils";
// components
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { executiveDashboardService } from "@/services/executive-dashboard.service";
// local imports
import {
  CompletionBar,
  EmptyBlock,
  ErrorBlock,
  LoadingBlock,
  PROJECT_STATUS,
  Pill,
  RiskBadges,
  SPRINT_STATUS,
  STAT_FILTER_LABEL,
  StatsTiles,
  errorMessage,
  formatCompletion,
  moduleStatusLabel,
  MemberPicture,
} from "./common";
import type { TDashboardStatFilter } from "./common";
import { ModuleTeamspaces } from "./module-teamspaces";
import { TeamStructureModal } from "./team-structure";
import { DashboardProjectTeamspaces } from "./teamspaces";

export type TProjectDetailView = "modules" | "sprints";

type Props = {
  workspaceSlug: string;
  projectId: string;
  onOpenTeamspace: (teamId: string) => void;
  view: TProjectDetailView;
  selectedId: string | null;
  onViewChange: (view: TProjectDetailView) => void;
  onSelect: (id: string | null) => void;
  /** opened from "Needs your attention": this stat card starts picked and its items are scrolled to */
  initialFilter?: TDashboardStatFilter | null;
};

function ItemList(props: { workspaceSlug: string; title: string; items: IDashboardWorkItem[]; empty: string }) {
  const { workspaceSlug, title, items, empty } = props;
  return (
    <div className="rounded-lg border border-subtle bg-surface-1">
      <p className="border-b border-subtle px-4 py-2.5 text-13 font-medium text-primary">
        {title} <span className="text-tertiary">({items.length})</span>
      </p>
      {items.length === 0 ? (
        <p className="px-4 py-4 text-12 text-tertiary">{empty}</p>
      ) : (
        <ul className="divide-y divide-subtle">
          {items.map((item) => (
            <li key={item.id}>
              <Link
                href={`/${workspaceSlug}/browse/${item.identifier}/`}
                className="flex items-center justify-between gap-3 px-4 py-2 text-12 hover:bg-layer-1"
              >
                <span className="min-w-0 truncate">
                  <span className="font-mono text-tertiary">{item.identifier}</span>{" "}
                  <span className="text-primary">{item.name}</span>
                </span>
                <span className="flex-shrink-0 text-tertiary">
                  {item.state_name}
                  {item.target_date ? ` · due ${renderFormattedDate(item.target_date)}` : ""}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const Breakdown = observer(function Breakdown(props: {
  workspaceSlug: string;
  data: IDashboardBreakdown;
  /** a module's page, linked from the top of its breakdown */
  moduleHref?: string;
}) {
  const { workspaceSlug, data, moduleHref } = props;
  // a module lists its overdue work items under each teamspace instead of on their own
  const teamspaces = data.teamspaces;
  const { getUserDetails } = useMember();
  // most loaded first (sorted by the API)
  const assignees = data.assignees;
  return (
    <div className="space-y-4">
      {moduleHref && (
        <Link
          href={moduleHref}
          className="flex w-fit items-center gap-1 text-12 font-medium text-accent-primary hover:underline"
        >
          Open module <ArrowRight className="size-3.5" />
        </Link>
      )}
      <StatsTiles stats={data.stats} />
      {teamspaces && <ModuleTeamspaces workspaceSlug={workspaceSlug} teamspaces={teamspaces} />}
      <div className="rounded-lg border border-subtle bg-surface-1">
        <p className="border-b border-subtle px-4 py-2.5 text-13 font-medium text-primary">By assignee</p>
        {assignees.length === 0 && data.unassigned.total === 0 ? (
          <p className="px-4 py-4 text-12 text-tertiary">No work items here yet.</p>
        ) : (
          <table className="w-full text-13">
            <thead className="text-left text-11 tracking-wide text-tertiary uppercase">
              <tr>
                <th className="px-4 py-2 font-medium">Assignee</th>
                <th className="px-3 py-2 text-right font-medium">Assigned</th>
                <th className="px-3 py-2 text-right font-medium">Completed</th>
                <th className="w-56 px-4 py-2 font-medium">Progress</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-subtle">
              {assignees.map((row) => (
                <tr key={row.member_id}>
                  <td className="px-4 py-2">
                    <span className="flex items-center gap-2">
                      <MemberPicture memberId={row.member_id} />
                      {getUserDetails(row.member_id)?.display_name ?? "Member"}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">{row.stats.total}</td>
                  <td className="px-3 py-2 text-right">{row.stats.completed}</td>
                  <td className="px-4 py-2">
                    <CompletionBar stats={row.stats} size="sm" />
                  </td>
                </tr>
              ))}
              {data.unassigned.total > 0 && (
                <tr>
                  <td className="px-4 py-2 text-tertiary">Unassigned</td>
                  <td className="px-3 py-2 text-right">{data.unassigned.total}</td>
                  <td className="px-3 py-2 text-right">{data.unassigned.completed}</td>
                  <td className="px-4 py-2">
                    <CompletionBar stats={data.unassigned} size="sm" />
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        )}
      </div>
      <div className={cn("grid grid-cols-1 gap-4", { "lg:grid-cols-2": !teamspaces })}>
        {!teamspaces && (
          <ItemList workspaceSlug={workspaceSlug} title="Overdue" items={data.overdue_items} empty="Nothing overdue." />
        )}
        <ItemList workspaceSlug={workspaceSlug} title="Blocked" items={data.blocked_items} empty="Nothing blocked." />
      </div>
    </div>
  );
});

function Row(props: {
  name: string;
  status: { label: string; className: string };
  dates: string;
  stats: IDashboardSprint["stats"];
  selected: boolean;
  onClick: () => void;
}) {
  const { name, status, dates, stats, selected, onClick } = props;
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "grid w-full grid-cols-1 items-center gap-3 px-4 py-3 text-left hover:bg-layer-1 md:grid-cols-[minmax(0,2fr)_repeat(4,minmax(0,1fr))_minmax(0,2fr)_auto]",
        { "bg-accent-subtle/40": selected }
      )}
    >
      <span className="min-w-0">
        <span className="flex items-center gap-2">
          <span className="truncate text-13 font-medium text-primary">{name}</span>
          <Pill className={status.className}>{status.label}</Pill>
        </span>
        <span className="block text-11 text-tertiary">{dates}</span>
      </span>
      <span className="text-12 text-secondary">
        <span className="font-medium text-primary">{stats.total}</span> total
      </span>
      <span className="text-12 text-secondary">
        <span className="font-medium text-primary">{stats.completed}</span> done
      </span>
      <span className="text-12 text-secondary">
        <span className="font-medium text-primary">{stats.in_progress}</span> in progress
      </span>
      <span className="text-12 text-secondary">
        <span className="font-medium text-primary">{stats.remaining}</span> remaining
      </span>
      <span className="space-y-1">
        <CompletionBar stats={stats} size="sm" />
        <RiskBadges stats={stats} />
      </span>
      <ChevronRight className={cn("h-4 w-4 text-tertiary transition-transform", { "rotate-90": selected })} />
    </button>
  );
}

/** The project leads and the leads of each teamspace on the dashboard (a role can hold several people). */
const LeadCards = observer(function LeadCards(props: { leads: IDashboardLead[] }) {
  const { getUserDetails } = useMember();
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {props.leads.map((lead) => {
        const names = lead.member_ids.map((memberId) => getUserDetails(memberId)?.display_name ?? "Someone");
        return (
          <div key={lead.key} className="space-y-3 rounded-lg border border-subtle bg-surface-1 p-4">
            <p className="text-11 font-medium tracking-wide text-tertiary uppercase">{lead.title}</p>
            {names.length > 0 ? (
              <span className="flex items-center gap-2.5">
                <span className="flex -space-x-1.5">
                  {lead.member_ids.map((memberId) => (
                    <MemberPicture key={memberId} memberId={memberId} size="lg" subtitle={lead.title} />
                  ))}
                </span>
                <span className="min-w-0 truncate text-14 font-semibold text-primary" title={names.join(", ")}>
                  {names.length > 2 ? `${names[0]} and ${names.length - 1} others` : names.join(" and ")}
                </span>
              </span>
            ) : (
              <p className="text-14 text-tertiary">No lead yet</p>
            )}
          </div>
        );
      })}
    </div>
  );
});

const range = (start: string | null, end: string | null) =>
  start || end ? `${start ? renderFormattedDate(start) : "?"} to ${end ? renderFormattedDate(end) : "?"}` : "No dates";

export const DashboardProjectDetail = observer(function DashboardProjectDetail(props: Props) {
  const { workspaceSlug, projectId, view, selectedId, onViewChange, onSelect, onOpenTeamspace, initialFilter } = props;
  const { data, error, mutate } = useSWR(`DASHBOARD_PROJECT_${projectId}`, () =>
    executiveDashboardService.getProject(workspaceSlug, projectId)
  );
  // the stat card picked above the Teamspaces list, which it narrows to that kind of work
  const [filter, setFilter] = useState<TDashboardStatFilter | null>(initialFilter ?? null);
  // the team structure (CTO, Project Manager, teamspaces) opened from the title row
  const [isStructureOpen, setIsStructureOpen] = useState(false);
  const itemsRef = useRef<HTMLElement>(null);
  const isLoaded = !!data;
  // arriving for a kind of work (overdue, blocked): bring its list into view, past the sprints
  useEffect(() => {
    if (initialFilter && isLoaded) itemsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [initialFilter, isLoaded]);
  const { data: breakdown, error: breakdownError } = useSWR(selectedId ? `DASHBOARD_${view}_${selectedId}` : null, () =>
    view === "sprints"
      ? executiveDashboardService.getSprint(workspaceSlug, projectId, selectedId as string)
      : executiveDashboardService.getModule(workspaceSlug, projectId, selectedId as string)
  );

  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;

  const status = PROJECT_STATUS[data.status];
  const rows: (IDashboardSprint | IDashboardModule)[] = view === "sprints" ? data.sprints : data.modules;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-20 font-semibold text-primary">{data.name}</h2>
        <Pill className={status.className} title={status.hint}>
          {status.label}
        </Pill>
        <span className="text-13 text-tertiary">{formatCompletion(data.stats.completion)} complete</span>
        {data.sprints_delivered.total > 0 && (
          <span className="text-13 text-tertiary">
            · {data.sprints_delivered.completed} of {data.sprints_delivered.total} sprints delivered
          </span>
        )}
        <button
          type="button"
          onClick={() => setIsStructureOpen(true)}
          className="ml-auto flex items-center gap-1.5 rounded-md border border-subtle px-3 py-1.5 text-13 font-medium text-secondary hover:bg-layer-1 hover:text-primary"
        >
          <Network className="size-4" /> Team structure
        </button>
      </div>
      <TeamStructureModal
        isOpen={isStructureOpen}
        onClose={() => setIsStructureOpen(false)}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        projectName={data.name}
        ctoIds={data.cto_ids}
        projectLeadIds={data.leads.find((lead) => lead.key === "project")?.member_ids ?? []}
        projectManagerIds={data.project_manager_ids}
      />
      <StatsTiles stats={data.stats} unassigned={data.unassigned} filter={filter} onFilterChange={setFilter} />

      <div className="flex w-fit items-center gap-1 self-start rounded-lg border border-subtle bg-layer-1/50 p-1">
        {(["sprints", "modules"] as const).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => onViewChange(key)}
            className={cn(
              "rounded-md px-3 py-1 text-12 font-medium transition-colors",
              view === key ? "bg-surface-1 text-primary shadow-raised-100" : "text-tertiary hover:text-secondary"
            )}
          >
            {key === "sprints" ? `Sprints (${data.sprints.length})` : `Modules (${data.modules.length})`}
          </button>
        ))}
      </div>

      {rows.length === 0 ? (
        <EmptyBlock
          title={view === "sprints" ? "No sprints in this project" : "No modules in this project"}
          description={
            (view === "sprints" ? data.cycles_enabled : data.modules_enabled)
              ? undefined
              : `${view === "sprints" ? "Sprints" : "Modules"} are turned off in this project's settings.`
          }
        />
      ) : (
        <div className="divide-y divide-subtle overflow-hidden rounded-lg border border-subtle bg-surface-1">
          {rows.map((row) => {
            const isSelected = row.id === selectedId;
            const sprint = view === "sprints" ? (row as IDashboardSprint) : null;
            const module = view === "modules" ? (row as IDashboardModule) : null;
            return (
              <div key={row.id}>
                <Row
                  name={row.name}
                  status={
                    sprint
                      ? SPRINT_STATUS[sprint.status]
                      : { label: moduleStatusLabel(module!.status), className: "bg-layer-1 text-secondary" }
                  }
                  dates={
                    sprint ? range(sprint.start_date, sprint.end_date) : range(module!.start_date, module!.target_date)
                  }
                  stats={row.stats}
                  selected={isSelected}
                  onClick={() => onSelect(isSelected ? null : row.id)}
                />
                {isSelected && (
                  <div className="border-t border-subtle bg-layer-1/30 p-4">
                    {breakdownError ? (
                      <ErrorBlock message={errorMessage(breakdownError)} />
                    ) : !breakdown ? (
                      <LoadingBlock />
                    ) : (
                      <Breakdown
                        workspaceSlug={workspaceSlug}
                        data={breakdown}
                        moduleHref={
                          module ? `/${workspaceSlug}/projects/${projectId}/modules/${module.id}/` : undefined
                        }
                      />
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      <LeadCards leads={data.leads} />

      <section ref={itemsRef} className="scroll-mt-4 space-y-3">
        <div>
          <h3 className="flex items-center gap-2 text-16 font-semibold text-primary">
            <Users className="h-4 w-4 text-accent-primary" /> Teamspaces
          </h3>
          {filter ? (
            <p className="text-12 text-tertiary">
              Showing only {STAT_FILTER_LABEL[filter]} work.{" "}
              <button
                type="button"
                onClick={() => setFilter(null)}
                className="font-medium text-accent-primary hover:underline"
              >
                Show all
              </button>
            </p>
          ) : (
            <p className="text-12 text-tertiary">
              Expand a teamspace to see its lead and members; open the sprint workload for per-person progress.
            </p>
          )}
        </div>
        <DashboardProjectTeamspaces
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          onOpen={onOpenTeamspace}
          filter={filter}
        />
      </section>
    </div>
  );
});
