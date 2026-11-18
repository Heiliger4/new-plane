import { STATE_GROUPS } from "@plane/constants";
import type { IProjectTeamCycle, TStateGroups } from "@plane/types";

const GROUPS: TStateGroups[] = ["completed", "started", "on_hold", "unstarted", "backlog", "cancelled"];

/** Stacked state-group bar for a cycle, computed only from team work items. */
export function TeamCycleProgressBar(props: { cycle: IProjectTeamCycle }) {
  const { cycle } = props;
  const total = Math.max(cycle.total_issues, 1);

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-12">
        <span className="text-secondary">
          {cycle.completed_issues}/{cycle.total_issues - cycle.cancelled_issues} done
        </span>
        <span className="font-medium text-primary">{cycle.progress}%</span>
      </div>
      <div className="flex h-2 w-full overflow-hidden rounded-full bg-layer-1">
        {GROUPS.map((group) => {
          const count = cycle[`${group}_issues` as const];
          if (!count) return null;
          return (
            <div
              key={group}
              title={`${STATE_GROUPS[group].label}: ${count}`}
              style={{ width: `${(count / total) * 100}%`, backgroundColor: STATE_GROUPS[group].color }}
            />
          );
        })}
      </div>
    </div>
  );
}
