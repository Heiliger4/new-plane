import { Fragment, useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { RefreshCw } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IKPILeaderboardRow } from "@plane/types";
import { CustomSelect, Loader } from "@plane/ui";
import { calculateTimeAgo, cn } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { getErrorMessage } from "@/components/performance/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";
// local imports
import { formatPoints, toMonthValue } from "../registry";
import { useKPICatalog } from "../use-kpi-catalog";
import { useGlobalTeams } from "@/components/project-teamspaces/global/use-global-teams";
import { KPIEmployeeOfTheMonth } from "./employee-of-the-month";
import { KPIScorecardModal } from "./scorecard-modal";

/** Rows grouped under their workspace teamspace, keeping the workspace ranking inside each group. */
const groupByTeamspace = (rows: IKPILeaderboardRow[]): [string, IKPILeaderboardRow[]][] => {
  const groups = new Map<string, IKPILeaderboardRow[]>();
  for (const row of rows) {
    const name = row.global_team_name ?? "No teamspace";
    groups.set(name, [...(groups.get(name) ?? []), row]);
  }
  return [...groups.entries()];
};

type Props = { workspaceSlug: string; initialTeamId?: string };

const ALL = "";

function SummaryCard(props: { label: string; value: string; hint: string }) {
  return (
    <div className="rounded-md border border-subtle p-4">
      <p className="text-12 text-tertiary">{props.label}</p>
      <p className="mt-1 text-20 font-semibold text-primary">{props.value}</p>
      <p className="mt-0.5 text-11 text-tertiary">{props.hint}</p>
    </div>
  );
}

const summarize = (rows: IKPILeaderboardRow[]) => {
  const completed = rows.reduce((sum, row) => sum + row.lifecycle.completed_count, 0);
  const onTime = rows.reduce((sum, row) => sum + row.lifecycle.on_time_count, 0);
  const difficulty = rows.reduce((sum, row) => sum + row.lifecycle.difficulty_points, 0);
  const qa = rows.reduce((sum, row) => sum + (row.lifecycle.qa_bugs ?? 0), 0);
  const prod = rows.reduce((sum, row) => sum + (row.lifecycle.prod_bugs ?? 0), 0);
  return {
    avgDifficulty: rows.length ? formatPoints(difficulty / rows.length) : "-",
    onTimeRate: completed ? `${Math.round((onTime / completed) * 100)}%` : "-",
    completed: completed.toString(),
    catchRate: qa + prod ? `${Math.round((qa / (qa + prod)) * 100)}%` : "-",
  };
};

export const KPILeaderboard = observer(function KPILeaderboard(props: Props) {
  const { workspaceSlug, initialTeamId } = props;
  const { getUserDetails } = useMember();
  const { getTemplate } = useKPICatalog(workspaceSlug);
  const [month, setMonth] = useState(() => toMonthValue(new Date()));
  const [teamId, setTeamId] = useState(initialTeamId ?? ALL);
  // a global teamspace (Frontend, Backend...): its people are ranked against each other
  const [globalTeamId, setGlobalTeamId] = useState(ALL);
  const [showAll, setShowAll] = useState(false);
  const { teams: globalTeams } = useGlobalTeams(workspaceSlug);
  const [scorecardMemberId, setScorecardMemberId] = useState<string | null>(null);
  const [isStarting, setIsStarting] = useState(false);
  const wasRunning = useRef(false);

  const { data: board, mutate: refreshBoard } = useSWR(
    `KPI_LEADERBOARD_${workspaceSlug}_${month}_${teamId}_${globalTeamId}`,
    () =>
      kpiFrameworkService.getLeaderboard(workspaceSlug, {
        month,
        ...(teamId ? { team_id: teamId } : {}),
        ...(globalTeamId ? { global_team_id: globalTeamId } : {}),
      }),
    { revalidateOnFocus: false }
  );

  const { data: calculation, mutate: refreshCalculation } = useSWR(
    `KPI_CALCULATION_${workspaceSlug}_${month}`,
    () => kpiFrameworkService.getCalculationStatus(workspaceSlug, month),
    {
      revalidateOnFocus: false,
      // poll while a calculation holds the lock
      refreshInterval: (latest) => (latest?.lock ? 3000 : 0),
    }
  );

  const isRunning = Boolean(calculation?.lock);
  const runningTrigger = calculation?.lock?.trigger_type;

  // when a calculation finishes, report it and reload the board
  useEffect(() => {
    if (wasRunning.current && !isRunning) {
      const failed = calculation?.last_run?.status === "failed";
      setToast({
        type: failed ? TOAST_TYPE.ERROR : TOAST_TYPE.SUCCESS,
        title: failed ? "Calculation failed" : "KPI scores updated",
        message: failed ? calculation?.last_run?.error || "Try again." : "KPI scores updated successfully.",
      });
      void refreshBoard();
    }
    wasRunning.current = isRunning;
  }, [isRunning, calculation, refreshBoard]);

  const handleRecalculate = async () => {
    setIsStarting(true);
    try {
      await kpiFrameworkService.recalculate(workspaceSlug, month);
      wasRunning.current = true;
      await refreshCalculation();
    } catch (error) {
      setToast({
        type: TOAST_TYPE.WARNING,
        title: "Calculation not started",
        message: getErrorMessage(error, "The calculation could not be started."),
      });
      await refreshCalculation();
    } finally {
      setIsStarting(false);
    }
  };

  const rows = board?.rows ?? [];
  const summary = summarize(rows);
  // the "Leaderboard size" setting decides how many rows show before "Show all"
  const size = board?.size ?? rows.length;
  const shownRows = showAll ? rows : rows.slice(0, size);
  const teamspaceScore = (name: string) => {
    const item = board?.teamspace_scores?.find((score) => score.name === name);
    return item ? Number(item.score).toFixed(1) : undefined;
  };
  const lastSuccess = calculation?.last_successful_run;
  const lastFailed = calculation?.last_run?.status === "failed";
  const statusDot = isRunning ? "bg-warning-primary" : lastFailed ? "bg-danger-primary" : "bg-success-primary";
  const statusText = isRunning
    ? runningTrigger === "scheduled"
      ? "Scheduled calculation in progress"
      : "Calculation in progress…"
    : lastFailed
      ? "Last calculation failed, retry available"
      : lastSuccess?.finished_at
        ? `Last calculated ${calculateTimeAgo(lastSuccess.finished_at)}`
        : "Not calculated yet for this month";

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="month"
            value={month}
            max={toMonthValue(new Date())}
            onChange={(event) => event.target.value && setMonth(event.target.value)}
            className="rounded-md border border-subtle bg-transparent px-2 py-1 text-13 text-primary"
            aria-label="Period"
          />
          {board?.can_view_all && (
            <CustomSelect
              value={teamId ? `team:${teamId}` : globalTeamId}
              label={
                teamId
                  ? (board?.teams.find((team) => team.id === teamId)?.name ?? "Teamspace")
                  : globalTeamId
                    ? (globalTeams.find((team) => team.id === globalTeamId)?.name ?? "Teamspace")
                    : "All teamspaces"
              }
              onChange={(value: string) => {
                setTeamId(ALL);
                setGlobalTeamId(value);
              }}
              buttonClassName="rounded-md border border-subtle px-2 py-1 text-13"
              maxHeight="lg"
            >
              <CustomSelect.Option value={ALL}>All teamspaces</CustomSelect.Option>
              {globalTeams.map((team) => (
                <CustomSelect.Option key={team.id} value={team.id}>
                  {team.name}
                </CustomSelect.Option>
              ))}
            </CustomSelect>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1.5 text-12 text-secondary">
            <span className={cn("h-2 w-2 rounded-full", statusDot)} />
            {statusText}
          </span>
          {calculation?.can_recalculate && (
            <Button variant="primary" onClick={() => void handleRecalculate()} disabled={isRunning || isStarting}>
              <RefreshCw className={cn("h-3.5 w-3.5", { "animate-spin": isRunning || isStarting })} />
              {isRunning
                ? runningTrigger === "scheduled"
                  ? "Scheduled calculation in progress"
                  : "Calculating…"
                : "Recalculate KPI scores"}
            </Button>
          )}
        </div>
      </div>

      <KPIEmployeeOfTheMonth
        workspaceSlug={workspaceSlug}
        month={month}
        onOpenMember={board?.can_view_all ? setScorecardMemberId : undefined}
      />

      {board && !board.can_view_all && (
        <p className="rounded-md bg-layer-1 px-3 py-2 text-13 text-secondary">
          You can see your own scores. Leads, directors and admins see the whole team.
        </p>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <SummaryCard label="Difficulty-wise" value={summary.avgDifficulty} hint="Average estimate points" />
        <SummaryCard label="Time-wise" value={summary.onTimeRate} hint="Completed on time or early" />
        <SummaryCard label="Count-wise" value={summary.completed} hint="Completed work items" />
        <SummaryCard label="Bug-wise" value={summary.catchRate} hint="QA catch rate before release" />
      </div>

      {!board ? (
        <Loader className="space-y-2">
          <Loader.Item height="36px" />
          <Loader.Item height="36px" />
          <Loader.Item height="36px" />
        </Loader>
      ) : (
        <>
          {(board.teamspace_scores?.length ?? 0) > 0 && (
            <div className="flex flex-col gap-2">
              <span className="text-12 font-medium text-secondary">Teamspace scores</span>
              <div className="grid grid-cols-[repeat(auto-fill,minmax(170px,1fr))] gap-2">
                {board.teamspace_scores?.map((item) => (
                  <div
                    key={item.global_team_id}
                    title="The sum of the members' scores divided by how many members there are"
                    className="flex flex-col gap-0.5 rounded-md border border-subtle px-3 py-2.5"
                  >
                    <span className="truncate text-11 font-semibold tracking-wide text-tertiary uppercase">
                      #{item.rank} {item.name}
                    </span>
                    <span className="text-18 font-semibold text-primary">{Number(item.score).toFixed(1)}</span>
                    <span className="text-11 text-tertiary">
                      average of {item.members} {item.members === 1 ? "member" : "members"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div className="overflow-x-auto rounded-md border border-subtle">
            <table className="w-full min-w-[720px] text-13">
              <thead className="bg-layer-1 text-left text-12 whitespace-nowrap text-tertiary">
                <tr>
                  <th className="w-14 px-4 py-2.5 font-medium">Rank</th>
                  <th className="px-3 py-2.5 font-medium">Member</th>
                  <th className="px-3 py-2.5 font-medium">Teamspaces</th>
                  <th className="px-3 py-2.5 text-right font-medium">Points</th>
                  <th className="px-3 py-2.5 text-right font-medium">KPI score</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-subtle">
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-3 py-8 text-center text-tertiary">
                      {!board.can_view_all
                        ? "You don't have a KPI score for this month. Only members of a project teamspace are scored; ask an admin to add you to one."
                        : board.run
                          ? "No members match the selected filters."
                          : "No scores for this month yet. Recalculate to score every teamspace member."}
                    </td>
                  </tr>
                )}
                {groupByTeamspace(shownRows).map(([group, groupRows]) => (
                  <Fragment key={`group-${group}`}>
                    <tr className="bg-layer-1">
                      <td colSpan={6} className="px-4 py-2 text-11 font-semibold tracking-wide text-tertiary uppercase">
                        {group} <span className="font-normal normal-case">· {groupRows.length}</span>
                        {teamspaceScore(group) !== undefined && (
                          <span className="font-normal normal-case"> · teamspace score {teamspaceScore(group)}</span>
                        )}
                      </td>
                    </tr>
                    {groupRows.map((row) => {
                      const user = getUserDetails(row.member_id);
                      return (
                        <tr key={row.id} className="whitespace-nowrap hover:bg-layer-1">
                          <td className="px-4 py-3 font-medium text-secondary">#{row.rank}</td>
                          <td className="px-3 py-3">
                            <span className="flex items-center gap-2">
                              <ButtonAvatars showTooltip={false} userIds={row.member_id} />
                              <span className="flex min-w-0 flex-col">
                                <span className="truncate text-primary">{user?.display_name ?? "Member"}</span>
                                <span
                                  className="truncate text-11 text-tertiary"
                                  title={getTemplate(row.template_key)?.name ?? row.template_key}
                                >
                                  {row.is_lead ? "Team lead" : "Engineer"}
                                </span>
                              </span>
                            </span>
                          </td>
                          <td className="max-w-48 truncate px-3 py-3 text-secondary" title={row.team_names.join(", ")}>
                            {row.team_names.join(", ") || (row.team_id ? "-" : "All projects")}
                          </td>
                          <td className="px-3 py-3 text-right">{formatPoints(row.lifecycle.total_points)}</td>
                          <td className="px-3 py-3 text-right text-14 font-semibold text-primary">
                            {Number(row.overall_score).toFixed(1)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <Button variant="secondary" size="sm" onClick={() => setScorecardMemberId(row.member_id)}>
                              Scorecard
                            </Button>
                          </td>
                        </tr>
                      );
                    })}
                  </Fragment>
                ))}
              </tbody>
            </table>
            {rows.length > size && (
              <button
                type="button"
                onClick={() => setShowAll((prev) => !prev)}
                className="w-full border-t border-subtle py-2.5 text-12 font-medium text-accent-primary hover:bg-layer-1"
              >
                {showAll ? `Show the top ${size}` : `Show all ${rows.length}`}
              </button>
            )}
          </div>
        </>
      )}

      <KPIScorecardModal
        workspaceSlug={workspaceSlug}
        memberId={scorecardMemberId}
        month={month}
        onClose={() => setScorecardMemberId(null)}
      />
    </div>
  );
});
