import { observer } from "mobx-react";
import useSWR from "swr";
import { Trophy } from "lucide-react";
// plane imports
import { Avatar } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";

type Props = {
  workspaceSlug: string;
  /** YYYY-MM */
  month: string;
  onOpenMember?: (memberId: string) => void;
};

const monthLabel = (value: string) =>
  new Date(`${value.slice(0, 7)}-01T00:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" });

/** One Employee of the Month per global teamspace, each team ranked on its own. */
export const KPIEmployeeOfTheMonth = observer(function KPIEmployeeOfTheMonth(props: Props) {
  const { workspaceSlug, month, onOpenMember } = props;
  const { getUserDetails } = useMember();
  const { data } = useSWR(
    `KPI_EMPLOYEE_OF_THE_MONTH_${workspaceSlug}_${month}`,
    () => kpiFrameworkService.getEmployeeOfTheMonth(workspaceSlug, month),
    { revalidateOnFocus: false }
  );
  if (!data || data.results.length === 0) return null;

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-baseline gap-2">
        <h3 className="flex items-center gap-2 text-14 font-semibold text-primary">
          <Trophy className="h-4 w-4 text-warning-primary" /> Employee of the Month
        </h3>
        <span className="text-12 text-tertiary">
          {monthLabel(data.period_start)} · one per teamspace
          {data.is_provisional ? " · month still running, leaders so far" : ""}
        </span>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {data.results.map((entry) => {
          const user = entry.winner ? getUserDetails(entry.winner.member_id) : undefined;
          return (
            <button
              key={entry.global_team.id}
              type="button"
              disabled={!entry.winner || !onOpenMember}
              onClick={() => entry.winner && onOpenMember?.(entry.winner.member_id)}
              className={cn(
                "relative flex items-center gap-3 overflow-hidden rounded-xl border p-3 text-left transition-shadow",
                entry.winner
                  ? "border-warning-subtle bg-gradient-to-br from-warning-subtle/60 to-transparent enabled:hover:shadow-raised-100"
                  : "border-dashed border-subtle"
              )}
            >
              {entry.winner ? (
                <>
                  <span className="relative flex-shrink-0">
                    <Avatar src={getFileURL(user?.avatar_url ?? "")} name={user?.display_name} size={40} />
                    <span className="absolute -right-1 -bottom-1 grid h-5 w-5 place-items-center rounded-full bg-warning-primary text-10 shadow-raised-100">
                      🏆
                    </span>
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-11 font-medium tracking-wide text-warning-primary uppercase">
                      {entry.global_team.name}
                    </span>
                    <span className="block truncate text-14 font-semibold text-primary">
                      {user?.display_name ?? "Member"}
                    </span>
                    <span className="block truncate text-11 text-tertiary">
                      {entry.winner.project_name ?? ""}
                      {entry.ranked > 1 ? ` · top of ${entry.ranked}` : ""}
                    </span>
                  </span>
                  {entry.winner.score !== null && (
                    <span className="text-18 font-semibold text-primary">{Math.round(Number(entry.winner.score))}</span>
                  )}
                </>
              ) : (
                <span className="min-w-0">
                  <span className="block text-11 font-medium tracking-wide text-tertiary uppercase">
                    {entry.global_team.name}
                  </span>
                  <span className="block text-12 text-tertiary">No scores yet</span>
                </span>
              )}
            </button>
          );
        })}
      </div>
    </section>
  );
});
