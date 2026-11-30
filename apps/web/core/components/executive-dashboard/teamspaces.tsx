import { Fragment, useState } from "react";
import type { ReactNode } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { AlertTriangle, ArrowRight, Ban, ChevronRight, Crown, Timer, Users } from "lucide-react";
// plane imports
import { PriorityIcon, StateGroupIcon } from "@plane/propel/icons";
import type {
  IDashboardProjectItems,
  IDashboardTeamspace,
  IDashboardWorkload,
  IDashboardWorkloadRow,
  IGlobalTeam,
} from "@plane/types";
import { CustomSelect } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import type { TDashboardMemberSprintItem } from "@/services/executive-dashboard.service";
import { executiveDashboardService } from "@/services/executive-dashboard.service";
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";
// local imports
import {
  CompletionBar,
  EmptyBlock,
  ErrorBlock,
  LoadingBlock,
  Pill,
  RiskBadges,
  SPRINT_STATUS,
  STAT_FILTER_LABEL,
  StatTile,
  errorMessage,
  formatCompletion,
  MemberPicture,
} from "./common";
import type { TDashboardStatFilter } from "./common";

type TProjectItem = IDashboardProjectItems["items"][number];

function ProjectItemRow(props: { workspaceSlug: string; item: TProjectItem }) {
  const { workspaceSlug, item } = props;
  return (
    <li>
      <Link
        href={`/${workspaceSlug}/browse/${item.identifier}/`}
        className="flex items-center gap-3 rounded-md py-2 pr-2 pl-8 text-12 hover:bg-layer-1"
      >
        <span className="min-w-0 flex-1 truncate">
          <span className="font-mono text-tertiary">{item.identifier}</span>{" "}
          <span className="text-primary">{item.name}</span>
        </span>
        {item.assignee_ids.length > 0 ? (
          <ButtonAvatars showTooltip userIds={item.assignee_ids} />
        ) : (
          <span className="text-tertiary">Unassigned</span>
        )}
        <span className="w-40 flex-shrink-0 truncate text-right text-tertiary">
          {item.state_name}
          {item.target_date ? ` · due ${renderFormattedDate(item.target_date)}` : ""}
        </span>
      </Link>
    </li>
  );
}

const inTeam = (team: IDashboardTeamspace, item: TProjectItem) =>
  item.assignee_ids.some((id) => team.member_ids.includes(id));

/**
 * The work behind the picked stat card, grouped by teamspace: an item is a teamspace's when one of its assignees is
 * a member (as in the teamspace counts), so an item shared across teamspaces shows under each. Unassigned items, and
 * items whose people are in none of the project's teamspaces, come last.
 */
function FilteredItems(props: {
  workspaceSlug: string;
  projectId: string;
  teams: IDashboardTeamspace[];
  filter: TDashboardStatFilter;
  onOpen: (teamId: string) => void;
}) {
  const { workspaceSlug, projectId, teams, filter, onOpen } = props;
  const { data, error, mutate } = useSWR(`DASHBOARD_PROJECT_ITEMS_${projectId}_${filter}`, () =>
    executiveDashboardService.getProjectItems(workspaceSlug, projectId, filter)
  );
  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;
  if (data.total === 0) return <EmptyBlock title={`No ${STAT_FILTER_LABEL[filter]} work items in this project`} />;

  const label = STAT_FILTER_LABEL[filter];
  const outside = data.items.filter((item) => !teams.some((team) => inTeam(team, item)));
  return (
    <div className="space-y-2">
      {data.total > data.items.length && (
        <p className="text-12 text-tertiary">
          Showing the first {data.items.length} of {data.total} {label} work items.
        </p>
      )}
      <div className="overflow-hidden rounded-xl border border-subtle bg-surface-1">
        {teams.map((team) => {
          const items = data.items.filter((item) => inTeam(team, item));
          return items.length === 0 ? null : (
            <TeamspaceRow
              key={team.id}
              team={team}
              onOpen={() => onOpen(team.id)}
              matching={{ label, items, workspaceSlug }}
            />
          );
        })}
        {outside.length > 0 && (
          <GroupRow
            title="Not in a teamspace"
            subtitle="Unassigned, or with people in none of this project's teamspaces"
            count={`${outside.length} ${label}`}
            defaultOpen
          >
            <ItemsBody workspaceSlug={workspaceSlug} items={outside} />
          </GroupRow>
        )}
      </div>
    </div>
  );
}

function ItemsBody(props: { workspaceSlug: string; items: TProjectItem[] }) {
  const { workspaceSlug, items } = props;
  return (
    <ul className="py-1">
      {items.map((item) => (
        <ProjectItemRow key={item.id} workspaceSlug={workspaceSlug} item={item} />
      ))}
    </ul>
  );
}

/** One collapsible row of the Teamspaces list: a teamspace, or the work that's in none of them. */
function GroupRow(props: {
  title: string;
  subtitle: ReactNode;
  count: string;
  /** completion bar, risk badges and actions; left blank (columns kept) for work outside the teamspaces */
  extra?: ReactNode;
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  const { title, subtitle, count, extra, defaultOpen = false, children } = props;
  const [isOpen, setIsOpen] = useState(defaultOpen);
  return (
    <div className="border-b border-subtle last:border-b-0">
      <div className="flex items-center gap-3 px-4 py-3">
        <button
          type="button"
          onClick={() => setIsOpen((prev) => !prev)}
          className="flex min-w-0 flex-1 items-center gap-3 text-left"
          aria-expanded={isOpen}
        >
          <ChevronRight
            className={cn("h-4 w-4 flex-shrink-0 text-tertiary transition-transform", { "rotate-90": isOpen })}
          />
          <span className="min-w-0">
            <span className="block truncate text-14 font-semibold text-primary">{title}</span>
            <span className="flex items-center gap-1.5 text-12 text-tertiary">{subtitle}</span>
          </span>
        </button>
        <span className="hidden w-28 text-right text-12 text-secondary md:block">{count}</span>
        {extra ?? (
          <>
            <span className="hidden w-52 md:block" />
            <span className="hidden w-40 lg:block" />
            <span className="w-[8.5rem] flex-shrink-0" />
          </>
        )}
      </div>
      {isOpen && <div className="border-t border-subtle bg-layer-1/30 px-4 pb-2">{children}</div>}
    </div>
  );
}

function MemberLine(props: { member: IDashboardTeamspace["members"][number]; isLast: boolean }) {
  const { member, isLast } = props;
  const { getUserDetails } = useMember();
  const user = getUserDetails(member.member_id);
  return (
    <div className={cn("relative flex items-center gap-3 py-2", member.is_lead ? "pl-4" : "pl-12")}>
      {!member.is_lead && (
        // tree connector from the lead down to each member
        <span
          className={cn(
            "absolute top-0 left-7 w-3 border-b border-l border-subtle",
            isLast ? "h-1/2 rounded-bl-md" : "h-full"
          )}
        />
      )}
      <MemberPicture memberId={member.member_id} subtitle={member.is_lead ? "Team Lead" : undefined} />
      <span className="flex min-w-0 flex-1 items-center gap-2">
        <span className="truncate text-13 text-primary">{user?.display_name ?? "Member"}</span>
        {member.is_lead && (
          <Pill className="bg-warning-subtle text-warning-primary">
            <Crown className="mr-1 h-3 w-3" /> Lead
          </Pill>
        )}
        {member.role && <span className="truncate text-12 text-tertiary">{member.role}</span>}
      </span>
      <span className="w-24 text-right text-12 text-secondary">
        {member.stats.completed}/{member.stats.total} items
      </span>
      <span className="w-48">
        <CompletionBar stats={member.stats} size="sm" />
      </span>
    </div>
  );
}

const TeamspaceRow = observer(function TeamspaceRow(props: {
  team: IDashboardTeamspace;
  onOpen: () => void;
  /** with a stat card picked: the team's matching items, shown (open) in place of its members */
  matching?: { label: string; items: TProjectItem[]; workspaceSlug: string };
}) {
  const { team, onOpen, matching } = props;
  const { getUserDetails } = useMember();
  const leadNames = team.lead_ids.map((id) => getUserDetails(id)?.display_name ?? "Lead");
  const others = team.members.filter((member) => !member.is_lead);
  return (
    <GroupRow
      title={team.name}
      subtitle={
        <>
          <Crown className="h-3 w-3 text-warning-primary" />
          {leadNames.length > 0 ? leadNames.join(", ") : "No lead"} · {others.length} member
          {others.length === 1 ? "" : "s"}
        </>
      }
      count={
        matching ? `${matching.items.length} ${matching.label}` : `${team.stats.completed}/${team.stats.total} items`
      }
      defaultOpen={!!matching}
      extra={
        <>
          <span className="hidden w-52 md:block">
            <CompletionBar stats={team.stats} size="sm" />
          </span>
          <span className="hidden w-40 lg:block">
            <RiskBadges stats={team.stats} />
          </span>
          <button
            type="button"
            onClick={onOpen}
            className="flex flex-shrink-0 items-center gap-1 rounded-md border border-subtle px-2.5 py-1 text-12 text-secondary hover:bg-layer-1 hover:text-primary"
          >
            Sprint workload <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </>
      }
    >
      {matching ? (
        <ItemsBody workspaceSlug={matching.workspaceSlug} items={matching.items} />
      ) : team.members.length === 0 ? (
        <p className="py-3 pl-8 text-12 text-tertiary">No members yet.</p>
      ) : (
        team.members.map((member, index) => (
          <MemberLine key={member.member_id} member={member} isLast={index === team.members.length - 1} />
        ))
      )}
    </GroupRow>
  );
});

/** The teamspaces of one project, each expandable into its lead and members. */
const projectTeamspaceService = new ProjectTeamspaceService();

/** The workspace's teamspaces (Settings, Teamspaces) that this project hasn't added yet: they have no work here, so
 * they aren't rows above, but they're listed so a new teamspace doesn't look lost. */
function NotInProject(props: { workspaceSlug: string; projectId: string; teams: IGlobalTeam[]; hasRows: boolean }) {
  const { workspaceSlug, projectId, teams, hasRows } = props;
  if (teams.length === 0) return null;
  const settingsUrl = `/${workspaceSlug}/settings/projects/${projectId}/features/teamspaces/`;
  return (
    <div
      className={cn(
        "flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3 text-12 text-tertiary",
        hasRows ? "border-t border-subtle bg-layer-1/40" : "rounded-xl border border-dashed border-subtle"
      )}
    >
      <span>Not in this project yet:</span>
      {teams.map((team) => (
        <Pill key={team.id} className="bg-layer-2 text-secondary">
          {team.name}
        </Pill>
      ))}
      <Link href={settingsUrl} className="ml-auto inline-flex items-center gap-1 text-accent-primary hover:underline">
        Add to this project <ArrowRight className="h-3 w-3" />
      </Link>
    </div>
  );
}

export const DashboardProjectTeamspaces = observer(function DashboardProjectTeamspaces(props: {
  workspaceSlug: string;
  projectId: string;
  onOpen: (teamId: string) => void;
  filter?: TDashboardStatFilter | null;
}) {
  const { workspaceSlug, projectId, onOpen, filter = null } = props;
  const { data, error, mutate } = useSWR(`DASHBOARD_TEAMSPACES_${workspaceSlug}`, () =>
    executiveDashboardService.getTeamspaces(workspaceSlug)
  );
  // every teamspace of the workspace, to name the ones this project doesn't have (a failure only hides that line)
  const { data: globalTeams } = useSWR(`GLOBAL_TEAMS_${workspaceSlug}`, () =>
    projectTeamspaceService.listGlobalTeams(workspaceSlug)
  );

  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;
  const teams = data.teamspaces.filter((team) => team.project_id === projectId);
  const notInProject = (globalTeams?.teams ?? []).filter((team) => !team.project_ids.includes(projectId));
  if (filter)
    return (
      <FilteredItems
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        teams={teams}
        filter={filter}
        onOpen={onOpen}
      />
    );
  if (teams.length === 0)
    return (
      <div className="space-y-3">
        <EmptyBlock
          title="No teamspaces in this project"
          description="Teamspaces show here once the project has them and you're a member (not a guest)."
        />
        <NotInProject workspaceSlug={workspaceSlug} projectId={projectId} teams={notInProject} hasRows={false} />
      </div>
    );

  return (
    <div className="overflow-hidden rounded-xl border border-subtle bg-surface-1">
      {teams.map((team) => (
        <TeamspaceRow key={team.id} team={team} onOpen={() => onOpen(team.id)} />
      ))}
      <NotInProject workspaceSlug={workspaceSlug} projectId={projectId} teams={notInProject} hasRows />
    </div>
  );
});

/** Heavier than 1.5 × the team's average sprint load, among people who have work. */
const heavyLoad = (row: IDashboardWorkloadRow, average: number) => average > 0 && row.assigned > average * 1.5;

function MemberItemRow(props: { workspaceSlug: string; item: TDashboardMemberSprintItem }) {
  const { workspaceSlug, item } = props;
  const done = item.state_group === "completed";
  return (
    <li>
      <Link
        href={`/${workspaceSlug}/browse/${item.identifier}/`}
        className="flex items-center gap-3 rounded-md px-3 py-2 text-13 hover:bg-layer-1"
      >
        <StateGroupIcon stateGroup={item.state_group ?? "unstarted"} />
        <span className="font-mono w-20 flex-shrink-0 text-12 text-tertiary">{item.identifier}</span>
        <span className={cn("min-w-0 flex-1 truncate", done ? "text-tertiary line-through" : "text-primary")}>
          {item.name}
        </span>
        {item.is_blocked && (
          <Pill className="bg-warning-subtle text-warning-primary">
            <Ban className="mr-1 h-3 w-3" /> Blocked
          </Pill>
        )}
        <span className="w-24 flex-shrink-0 truncate text-12 text-secondary">{item.state_name ?? "-"}</span>
        <PriorityIcon priority={item.priority ?? "none"} size={14} />
        <span
          className={cn(
            "w-24 flex-shrink-0 text-right text-12",
            item.is_overdue ? "font-medium text-danger-primary" : "text-tertiary"
          )}
        >
          {item.target_date ? renderFormattedDate(item.target_date) : "No due date"}
        </span>
      </Link>
    </li>
  );
}

/** The person's items in this sprint, loaded only when their row is opened. */
function MemberSprintItems(props: { workspaceSlug: string; teamId: string; sprintId: string; memberId: string }) {
  const { workspaceSlug, teamId, sprintId, memberId } = props;
  const { data, error, mutate } = useSWR(`DASHBOARD_MEMBER_ITEMS_${teamId}_${sprintId}_${memberId}`, () =>
    executiveDashboardService.getMemberSprintItems(workspaceSlug, teamId, sprintId, memberId)
  );
  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;
  if (data.items.length === 0) return <p className="px-3 py-2 text-12 text-tertiary">No items in this sprint.</p>;
  return (
    <ul className="space-y-0.5">
      {data.items.map((item) => (
        <MemberItemRow key={item.id} workspaceSlug={workspaceSlug} item={item} />
      ))}
    </ul>
  );
}

const WorkloadTable = observer(function WorkloadTable(props: {
  data: IDashboardWorkload;
  workspaceSlug: string;
  teamId: string;
  sprintId: string;
}) {
  const { data, workspaceSlug, teamId, sprintId } = props;
  const { getUserDetails } = useMember();
  const [openMemberId, setOpenMemberId] = useState<string | null>(null);
  const loaded = data.members.filter((row) => row.assigned > 0);
  const average = loaded.length ? loaded.reduce((sum, row) => sum + row.assigned, 0) / loaded.length : 0;
  const maxAssigned = Math.max(1, ...data.members.map((row) => row.assigned));

  return (
    <div className="overflow-x-auto rounded-lg border border-subtle bg-surface-1">
      <table className="w-full min-w-[860px] text-13">
        <thead className="bg-layer-1 text-left text-11 tracking-wide whitespace-nowrap text-tertiary uppercase">
          <tr>
            <th className="px-4 py-2.5 font-medium">Team member</th>
            <th className="px-3 py-2.5 font-medium">Role</th>
            <th className="px-3 py-2.5 font-medium">Assigned items</th>
            <th className="px-3 py-2.5 text-right font-medium">Completed items</th>
            <th className="px-3 py-2.5 font-medium" title="Open work across every project you can see">
              All projects
            </th>
            <th className="w-64 px-4 py-2.5 font-medium">Progress</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-subtle">
          {data.members.length === 0 && (
            <tr>
              <td colSpan={6} className="px-4 py-8 text-center text-tertiary">
                This teamspace has no members.
              </td>
            </tr>
          )}
          {data.members.map((row) => {
            const user = getUserDetails(row.member_id);
            const isHeavy = heavyLoad(row, average);
            const canOpen = row.assigned > 0;
            const isOpen = canOpen && openMemberId === row.member_id;
            return (
              <Fragment key={row.member_id}>
                <tr
                  className={cn(
                    "whitespace-nowrap",
                    canOpen && "cursor-pointer hover:bg-layer-1/50",
                    isOpen && "bg-layer-1/50"
                  )}
                  onClick={canOpen ? () => setOpenMemberId(isOpen ? null : row.member_id) : undefined}
                  aria-expanded={canOpen ? isOpen : undefined}
                >
                  <td className="px-4 py-3">
                    <span className="flex items-center gap-2">
                      <ChevronRight
                        className={cn(
                          "h-3.5 w-3.5 flex-shrink-0 text-tertiary transition-transform",
                          !canOpen && "invisible",
                          isOpen && "rotate-90"
                        )}
                      />
                      <MemberPicture memberId={row.member_id} subtitle={row.is_lead ? "Team Lead" : undefined} />
                      <span className="text-primary">{user?.display_name ?? "Member"}</span>
                      {row.is_lead && <Pill className="bg-warning-subtle text-warning-primary">Lead</Pill>}
                    </span>
                  </td>
                  <td className="px-3 py-3 text-secondary">{row.role || "-"}</td>
                  <td className="px-3 py-3">
                    <span className="flex items-center gap-2">
                      <span className="w-6 text-right font-medium text-primary">{row.assigned}</span>
                      {/* relative load: makes imbalances visible at a glance */}
                      <span className="h-1.5 w-24 overflow-hidden rounded-full bg-layer-1">
                        <span
                          className={cn("block h-full rounded-full", isHeavy ? "bg-danger-primary" : "bg-layer-3")}
                          style={{ width: `${(row.assigned / maxAssigned) * 100}%` }}
                        />
                      </span>
                      {isHeavy && (
                        <span className="flex items-center gap-1 text-11 text-danger-primary">
                          <AlertTriangle className="h-3 w-3" /> Heavy load
                        </span>
                      )}
                    </span>
                  </td>
                  <td className="px-3 py-3 text-right text-primary">{row.completed}</td>
                  <td className="px-3 py-3 text-12 text-secondary">
                    {row.all_projects.project_count === 0 ? (
                      <span className="text-tertiary">No other work</span>
                    ) : (
                      <>
                        <span className="font-medium text-primary">{row.all_projects.open} open</span> in{" "}
                        {row.all_projects.project_count} project{row.all_projects.project_count === 1 ? "" : "s"}
                      </>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {row.assigned === 0 ? (
                      <span className="text-12 text-tertiary">No items in this sprint</span>
                    ) : (
                      <span className="flex items-center gap-3">
                        <span className="font-mono w-14 text-12 text-primary">
                          {row.completed}/{row.assigned}
                        </span>
                        <span className="h-2 flex-1 overflow-hidden rounded-full bg-layer-1">
                          <span
                            className={cn(
                              "block h-full rounded-full",
                              (row.completion ?? 0) >= 100 ? "bg-success-primary" : "bg-accent-primary"
                            )}
                            style={{ width: `${Math.min(100, row.completion ?? 0)}%` }}
                          />
                        </span>
                        <span className="w-10 text-right text-12 font-medium text-primary">
                          {formatCompletion(row.completion)}
                        </span>
                      </span>
                    )}
                    {row.overdue > 0 && (
                      <span className="mt-0.5 block text-11 text-danger-primary">{row.overdue} overdue</span>
                    )}
                  </td>
                </tr>
                {isOpen && (
                  <tr className="bg-layer-1/30">
                    <td colSpan={6} className="px-6 py-3">
                      <MemberSprintItems
                        workspaceSlug={workspaceSlug}
                        teamId={teamId}
                        sprintId={sprintId}
                        memberId={row.member_id}
                      />
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
});

export const DashboardTeamspaceDetail = observer(function DashboardTeamspaceDetail(props: {
  workspaceSlug: string;
  teamId: string;
  sprintId: string | null;
  onSprintChange: (sprintId: string) => void;
}) {
  const { workspaceSlug, teamId, sprintId, onSprintChange } = props;
  const { getUserDetails } = useMember();
  const {
    data: team,
    error,
    mutate,
  } = useSWR(`DASHBOARD_TEAMSPACE_${teamId}`, () => executiveDashboardService.getTeamspace(workspaceSlug, teamId));
  const activeSprintId = sprintId ?? team?.default_sprint_id ?? null;
  const { data: workload, error: workloadError } = useSWR(
    activeSprintId ? `DASHBOARD_WORKLOAD_${teamId}_${activeSprintId}` : null,
    () => executiveDashboardService.getWorkload(workspaceSlug, teamId, activeSprintId as string)
  );

  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!team) return <LoadingBlock />;

  const sprint = team.sprints.find((item) => item.id === activeSprintId);
  const others = team.member_ids.filter((id) => !team.lead_ids.includes(id));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h2 className="text-20 font-semibold text-primary">{team.name}</h2>
          <p className="text-13 text-tertiary">{team.project_name}</p>
        </div>
        <div className="flex flex-wrap items-center gap-4 text-12 text-secondary">
          <span className="flex items-center gap-1.5">
            <Crown className="h-3.5 w-3.5 text-warning-primary" />
            {team.lead_ids.length > 0 ? (
              <>
                <span className="flex -space-x-1">
                  {team.lead_ids.map((id) => (
                    <MemberPicture key={id} memberId={id} subtitle="Team Lead" />
                  ))}
                </span>
                {team.lead_ids.map((id) => getUserDetails(id)?.display_name ?? "Lead").join(", ")}
              </>
            ) : (
              "No lead"
            )}
          </span>
          <span className="flex items-center gap-1.5">
            <Users className="h-3.5 w-3.5" />
            <ButtonAvatars showTooltip userIds={others} />
            {others.length} member{others.length === 1 ? "" : "s"}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatTile label="Team work items" value={team.stats.total} />
        <StatTile label="Completed" value={team.stats.completed} hint={formatCompletion(team.stats.completion)} />
        <StatTile label="Overdue" value={team.stats.overdue} tone={team.stats.overdue ? "danger" : undefined} />
        <StatTile label="Blocked" value={team.stats.blocked} tone={team.stats.blocked ? "warning" : undefined} />
      </div>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="flex items-center gap-2 text-14 font-semibold text-primary">
            <Timer className="h-4 w-4" /> Workload per sprint
          </h3>
          {team.sprints.length > 0 && (
            <CustomSelect
              value={activeSprintId}
              label={
                <span className="flex items-center gap-2">
                  {sprint?.name ?? "Select a sprint"}
                  {sprint && (
                    <Pill className={SPRINT_STATUS[sprint.status].className}>{SPRINT_STATUS[sprint.status].label}</Pill>
                  )}
                </span>
              }
              onChange={(value: string) => onSprintChange(value)}
              buttonClassName="rounded-md border border-subtle px-3 py-1.5 text-13"
              optionsClassName="w-72"
            >
              {team.sprints.map((item) => (
                <CustomSelect.Option key={item.id} value={item.id}>
                  <span className="flex w-full items-center justify-between gap-2">
                    <span className="truncate">{item.name}</span>
                    <span className="text-11 text-tertiary">{SPRINT_STATUS[item.status].label}</span>
                  </span>
                </CustomSelect.Option>
              ))}
            </CustomSelect>
          )}
        </div>
        {sprint?.start_date && sprint?.end_date && (
          <p className="text-12 text-tertiary">
            {renderFormattedDate(sprint.start_date)} to {renderFormattedDate(sprint.end_date)} · counts each
            person&apos;s items in this sprint (cancelled items excluded)
          </p>
        )}
        {team.sprints.length === 0 ? (
          <EmptyBlock
            title="No sprints yet"
            description="Create a sprint in this project to see per-person workload."
          />
        ) : workloadError ? (
          <ErrorBlock message={errorMessage(workloadError)} />
        ) : !workload ? (
          <LoadingBlock />
        ) : (
          <>
            <WorkloadTable
              key={activeSprintId}
              data={workload}
              workspaceSlug={workspaceSlug}
              teamId={teamId}
              sprintId={activeSprintId as string}
            />
            <p className="text-12 text-tertiary">
              Team total in this sprint: {workload.team_stats.completed}/{workload.team_stats.total} items (
              {formatCompletion(workload.team_stats.completion)}). Items shared by several people count once here and
              once for each assignee above.
            </p>
          </>
        )}
      </section>
    </div>
  );
});
