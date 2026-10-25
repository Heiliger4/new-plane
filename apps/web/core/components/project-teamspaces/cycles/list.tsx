import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Info, TrendingDown, TrendingUp } from "lucide-react";
// plane imports
import { CalendarLayoutIcon, CycleIcon } from "@plane/propel/icons";
import type { IProjectTeamCycle, TProjectTeamCycleStatus } from "@plane/types";
import { CircularProgressIndicator, Loader } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
// local imports
import { TeamCycleBurndownChart } from "./burndown-chart";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string };

type TCycleTab = "current" | "upcoming" | "completed";

const TAB_STATUSES: Record<TCycleTab, TProjectTeamCycleStatus[]> = {
  current: ["CURRENT"],
  upcoming: ["UPCOMING", "DRAFT"],
  completed: ["COMPLETED"],
};

export const TeamspaceCyclesList = observer(function TeamspaceCyclesList(props: Props) {
  const { workspaceSlug, projectId, teamspaceId } = props;
  const [tab, setTab] = useState<TCycleTab>("current");
  const { teamCycleMap, fetchTeamCycles, getTeamspaceById } = useProjectTeamspace();
  const { getProjectById } = useProject();
  const project = getProjectById(projectId);
  const version = getTeamspaceById(teamspaceId)?.updated_at;
  const { error } = useSWR(`PROJECT_TEAMSPACE_CYCLES_${teamspaceId}_${version}`, () =>
    fetchTeamCycles(workspaceSlug, projectId, teamspaceId)
  );
  const cycles = teamCycleMap[teamspaceId];

  if (project && !project.cycle_view)
    return (
      <div className="grid h-full place-items-center p-6 text-center text-13 text-secondary">
        Cycles are turned off for this project.
      </div>
    );
  if (error)
    return <div className="grid h-full place-items-center text-13 text-secondary">Cycles could not be loaded.</div>;

  const visibleCycles = (cycles ?? []).filter((cycle) => TAB_STATUSES[tab].includes(cycle.status));

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-4 border-b border-subtle px-page-x">
        {(Object.keys(TAB_STATUSES) as TCycleTab[]).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={cn("-mb-px border-b-2 border-transparent py-3 text-14 text-secondary capitalize", {
              "border-accent-primary font-medium text-primary": tab === key,
            })}
          >
            {key}
          </button>
        ))}
      </div>
      <div className="flex-1 overflow-y-auto">
        {!cycles ? (
          <Loader className="space-y-2 px-page-x py-4">
            <Loader.Item height="200px" />
          </Loader>
        ) : visibleCycles.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center">
            <CycleIcon className="h-8 w-8 text-tertiary" />
            <p className="text-13 text-secondary">No {tab} cycles in this project.</p>
          </div>
        ) : (
          visibleCycles.map((cycle) => (
            <TeamCycleBlock
              key={cycle.id}
              cycle={cycle}
              href={`/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}/cycles/${cycle.id}`}
            />
          ))
        )}
      </div>
    </div>
  );
});

function TeamCycleBlock(props: { cycle: IProjectTeamCycle; href: string }) {
  const { cycle, href } = props;
  const scope = cycle.total_issues - cycle.cancelled_issues;
  const pending = scope - cycle.completed_issues;
  const hasBurndown = cycle.burndown.length > 1;

  return (
    <section className="border-b border-subtle">
      <div className="flex flex-wrap items-center gap-4 border-b border-subtle px-page-x py-4">
        <CircularProgressIndicator size={48} percentage={cycle.progress} strokeWidth={3}>
          <span className="text-12 font-medium text-primary">{cycle.progress}%</span>
        </CircularProgressIndicator>
        <Link href={href} className="min-w-0 flex-1 truncate text-18 font-semibold text-primary hover:underline">
          {cycle.name}
        </Link>
        <span className="flex items-center gap-1.5 rounded-md border border-subtle px-2 py-1 text-12 text-secondary">
          <CalendarLayoutIcon className="h-3.5 w-3.5" />
          {cycle.start_date ? renderFormattedDate(cycle.start_date) : "No dates"}
          {cycle.end_date ? ` - ${renderFormattedDate(cycle.end_date)}` : ""}
        </span>
        <ButtonAvatars showTooltip={false} userIds={cycle.owned_by_id} />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-[360px_1fr]">
        <div className="space-y-4 border-subtle px-page-x py-4 text-13 lg:border-r">
          <div>
            <p className="text-12 text-tertiary">Breakdown of this cycle&apos;s team work items</p>
            {cycle.trailing_by !== null && (
              <p
                className={cn("mt-1 flex items-center gap-2 text-14 font-medium", {
                  "text-danger-primary": cycle.trailing_by > 0,
                  "text-success-primary": cycle.trailing_by <= 0,
                })}
              >
                {cycle.trailing_by > 0 ? <TrendingDown className="h-4 w-4" /> : <TrendingUp className="h-4 w-4" />}
                {cycle.trailing_by > 0
                  ? `Trailing by ${cycle.trailing_by} work item${cycle.trailing_by === 1 ? "" : "s"}`
                  : cycle.trailing_by < 0
                    ? `Ahead by ${-cycle.trailing_by} work item${cycle.trailing_by === -1 ? "" : "s"}`
                    : "On track"}
              </p>
            )}
            <p className="mt-1 text-12 text-tertiary">
              {cycle.total_issues} of {cycle.project_total_issues} work items in this cycle belong to the team.
            </p>
          </div>
          <div className="space-y-2 border-t border-subtle pt-3">
            <p className="text-12 text-tertiary">Work items by state groups on chart</p>
            {cycle.ideal_pending_today !== null && (
              <Row
                label="Today's ideal pending"
                value={Math.round(cycle.ideal_pending_today)}
                swatch="#93a3c4"
                dashed
              />
            )}
            <Row label="Pending" value={pending} swatch="#22c55e" />
            <Row label="Started" value={cycle.started_issues} swatch="#f59e0b" />
            <Row label="Scope" value={scope} swatch="#1d4ed8" />
          </div>
          <div className="space-y-2 border-t border-subtle pt-3">
            <p className="text-12 text-tertiary">Other state groups</p>
            <Row label="Done" value={cycle.completed_issues} />
            <Row label="Unstarted" value={cycle.unstarted_issues} />
            <Row label="Backlog" value={cycle.backlog_issues} />
          </div>
          <p className="flex items-center gap-1.5 border-t border-subtle pt-3 text-12 text-tertiary">
            <Info className="h-3.5 w-3.5" /> Excluded {cycle.cancelled_issues} cancelled work item
            {cycle.cancelled_issues === 1 ? "" : "s"}
          </p>
        </div>
        <div className="px-page-x py-4">
          <p className="mb-3 text-13 text-secondary">
            <span className="font-medium text-primary">Burn-down</span> for team work items
          </p>
          {hasBurndown ? (
            <TeamCycleBurndownChart cycle={cycle} scope={scope} />
          ) : (
            <p className="py-16 text-center text-13 text-tertiary">
              The burn-down starts once the cycle has dates and has begun.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}

function Row(props: { label: string; value: number; swatch?: string; dashed?: boolean }) {
  const { label, value, swatch, dashed } = props;
  return (
    <div className="flex items-center justify-between">
      <span className="flex items-center gap-2 text-primary">
        {swatch && (
          <span
            className="inline-block w-3"
            style={{ borderTop: `2px ${dashed ? "dashed" : "solid"} ${swatch}` }}
            aria-hidden="true"
          />
        )}
        {label}
      </span>
      <span className="text-primary">{value}</span>
    </div>
  );
}
