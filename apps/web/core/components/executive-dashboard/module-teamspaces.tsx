import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { AlertTriangle, ChevronRight, Users } from "lucide-react";
// plane imports
import type { IDashboardModuleTeamspace } from "@plane/types";
import { cn, getDate, renderFormattedDate } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
// local imports
import { CompletionBar, MemberPicture } from "./common";

type TOverdueItem = IDashboardModuleTeamspace["overdue_items"][number];

/** Whole days between a due date ("YYYY-MM-DD") and today. */
function daysLate(targetDate: string | null) {
  const due = getDate(targetDate);
  if (!due) return null;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  due.setHours(0, 0, 0, 0);
  return Math.round((today.getTime() - due.getTime()) / 86_400_000);
}

const People = observer(function People(props: { ids: string[]; empty?: string }) {
  const { ids, empty = "No lead yet" } = props;
  const { getUserDetails } = useMember();
  if (ids.length === 0) return <span className="text-warning-primary">{empty}</span>;
  const names = ids.map((id) => getUserDetails(id)?.display_name ?? "Member");
  return (
    <span className="flex min-w-0 items-center gap-1.5">
      <span className="flex flex-shrink-0 -space-x-1">
        {ids.map((id) => (
          <MemberPicture key={id} memberId={id} size="sm" />
        ))}
      </span>
      <span className="truncate" title={names.join(", ")}>
        {names.length > 2 ? `${names[0]} and ${names.length - 1} others` : names.join(" and ")}
      </span>
    </span>
  );
});

// the overdue list's columns: work item, assigned to, teamspace, due
const cols = "md:grid-cols-[minmax(0,2fr)_minmax(0,1.2fr)_minmax(0,1fr)_auto]";

function OverdueList(props: { workspaceSlug: string; team: IDashboardModuleTeamspace }) {
  const { workspaceSlug, team } = props;
  return (
    <div className="mx-4 mb-3 rounded-md border border-danger-subtle bg-surface-1 md:ml-10">
      <p className="flex items-center gap-1.5 px-3 pt-2.5 pb-1.5 text-12 font-medium text-danger-primary">
        <AlertTriangle className="size-3.5" /> Overdue in {team.name} ({team.stats.overdue})
      </p>
      <div
        className={`hidden gap-3 px-3 pb-1 text-11 font-medium tracking-wide text-tertiary uppercase md:grid ${cols}`}
      >
        <span>Work item</span>
        <span>Assigned to</span>
        <span>Teamspace</span>
        <span className="text-right">Due</span>
      </div>
      <ul className="divide-y divide-subtle">
        {team.overdue_items.map((item: TOverdueItem) => {
          const late = daysLate(item.target_date);
          return (
            <li key={item.id} className={`grid grid-cols-1 gap-1.5 px-3 py-2 text-12 md:items-center md:gap-3 ${cols}`}>
              <Link href={`/${workspaceSlug}/browse/${item.identifier}/`} className="min-w-0 hover:underline">
                <span className="block truncate">
                  <span className="font-mono text-tertiary">{item.identifier}</span>{" "}
                  <span className="text-primary">{item.name}</span>
                </span>
                <span className="text-11 text-tertiary">{item.state_name}</span>
              </Link>
              <span className="min-w-0 text-secondary">
                {item.assignee_ids.length > 0 ? (
                  <People ids={item.assignee_ids} />
                ) : (
                  <span className="flex flex-col">
                    <span className="text-warning-primary">Unassigned</span>
                    {item.created_by_id && (
                      <span className="flex items-center gap-1 text-11 text-tertiary">
                        created by <People ids={[item.created_by_id]} />
                      </span>
                    )}
                  </span>
                )}
              </span>
              <span className="min-w-0 truncate text-secondary" title={item.teamspace_names.join(", ")}>
                {item.teamspace_names.length > 0 ? (
                  item.teamspace_names.join(", ")
                ) : (
                  <span className="text-tertiary">No teamspace</span>
                )}
              </span>
              <span className="text-danger-primary md:text-right">
                {item.target_date ? renderFormattedDate(item.target_date) : ""}
                {late !== null && late > 0 && (
                  <span className="block text-11 text-tertiary">
                    {late} {late === 1 ? "day" : "days"} late
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ul>
      {team.stats.overdue > team.overdue_items.length && (
        <p className="border-t border-subtle px-3 py-2 text-11 text-tertiary">
          and {team.stats.overdue - team.overdue_items.length} more
        </p>
      )}
    </div>
  );
}

const keyOf = (team: IDashboardModuleTeamspace) => team.id ?? "none";

/**
 * A module's progress per teamspace, each with its lead; a team with overdue work items opens to list them, with
 * who each is assigned to.
 */
export function ModuleTeamspaces(props: { workspaceSlug: string; teamspaces: IDashboardModuleTeamspace[] }) {
  const { workspaceSlug, teamspaces } = props;
  const [openId, setOpenId] = useState<string | null>(null);

  return (
    <div className="rounded-lg border border-subtle bg-surface-1">
      <p className="flex flex-wrap items-baseline gap-x-2 border-b border-subtle px-4 py-2.5 text-13 font-medium text-primary">
        <span className="flex items-center gap-2">
          <Users className="size-4 text-tertiary" /> By teamspace
        </span>
        {teamspaces.some((team) => team.stats.overdue > 0) && (
          <span className="font-normal text-11 text-tertiary">Select a team to see its overdue work items</span>
        )}
      </p>
      {teamspaces.length === 0 ? (
        <p className="px-4 py-4 text-12 text-tertiary">No work items here yet.</p>
      ) : (
        <div>
          <div className="hidden grid-cols-[16px_minmax(0,2fr)_repeat(4,56px)_minmax(0,1.6fr)] gap-3 px-4 py-2 text-11 font-medium tracking-wide text-tertiary uppercase md:grid">
            <span />
            <span>Teamspace and lead</span>
            <span className="text-right">Items</span>
            <span className="text-right">Done</span>
            <span className="text-right">Doing</span>
            <span className="text-right">Overdue</span>
            <span>Progress</span>
          </div>
          {teamspaces.map((team) => {
            const key = keyOf(team);
            const hasOverdue = team.stats.overdue > 0;
            const isOpen = hasOverdue && openId === key;
            return (
              <div key={key} className="border-t border-subtle">
                <button
                  type="button"
                  disabled={!hasOverdue}
                  aria-expanded={hasOverdue ? isOpen : undefined}
                  onClick={() => setOpenId(isOpen ? null : key)}
                  className={cn(
                    "grid w-full grid-cols-[16px_minmax(0,1fr)] items-center gap-x-3 gap-y-1.5 px-4 py-2.5 text-left text-13 md:grid-cols-[16px_minmax(0,2fr)_repeat(4,56px)_minmax(0,1.6fr)]",
                    hasOverdue ? "hover:bg-layer-1" : "cursor-default",
                    { "bg-layer-1/60": isOpen }
                  )}
                >
                  {hasOverdue ? (
                    <ChevronRight
                      className={cn("size-4 text-tertiary transition-transform", { "rotate-90": isOpen })}
                    />
                  ) : (
                    <span />
                  )}
                  <span className="min-w-0">
                    <span className={cn("block truncate font-medium", team.id ? "text-primary" : "text-secondary")}>
                      {team.name}
                    </span>
                    {team.id ? (
                      <span className="flex items-center gap-1 text-11 text-tertiary">
                        Lead: <People ids={team.lead_ids} />
                      </span>
                    ) : (
                      <span className="text-11 text-tertiary">People in no teamspace</span>
                    )}
                  </span>
                  <span className="col-start-2 flex gap-3 text-12 text-secondary md:hidden">
                    <span>{team.stats.total} items</span>
                    <span>{team.stats.completed} done</span>
                    <span>{team.stats.in_progress} doing</span>
                    <span className={cn({ "font-medium text-danger-primary": hasOverdue })}>
                      {team.stats.overdue} overdue
                    </span>
                  </span>
                  <span className="hidden text-right text-secondary md:block">{team.stats.total}</span>
                  <span className="hidden text-right text-secondary md:block">{team.stats.completed}</span>
                  <span className="hidden text-right text-secondary md:block">{team.stats.in_progress}</span>
                  <span
                    className={cn(
                      "hidden text-right md:block",
                      hasOverdue ? "font-medium text-danger-primary" : "text-secondary"
                    )}
                  >
                    {team.stats.overdue}
                  </span>
                  <span className="col-start-2 md:col-start-auto">
                    <CompletionBar stats={team.stats} size="sm" />
                  </span>
                </button>
                {isOpen && <OverdueList workspaceSlug={workspaceSlug} team={team} />}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
