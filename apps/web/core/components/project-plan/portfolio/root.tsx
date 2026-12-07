import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import type { TPlanHealth } from "@plane/types";
import { Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// local imports
import {
  HEALTH_META,
  HealthChip,
  PlanProgress,
  getPlanErrorMessage,
  planService,
  shortDate,
  useMemberName,
} from "../helpers";

type Props = { workspaceSlug: string };

/** Every project with a plan, worst health first. */
export const PlanPortfolioRoot = observer(function PlanPortfolioRoot(props: Props) {
  const { workspaceSlug } = props;
  const memberName = useMemberName();
  const [health, setHealth] = useState<TPlanHealth | "all">("all");
  const { data, error } = useSWR(`PLAN_PORTFOLIO_${workspaceSlug}`, () => planService.portfolio(workspaceSlug));

  if (error) return <div className="p-page-x py-6 text-13 text-danger-primary">{getPlanErrorMessage(error)}</div>;
  if (!data)
    return (
      <Loader className="space-y-2 px-page-x py-6">
        <Loader.Item height="40px" />
        <Loader.Item height="240px" />
      </Loader>
    );

  const rows = data.filter((row) => health === "all" || row.health === health);
  const filters: { key: TPlanHealth | "all"; label: string }[] = [
    { key: "all", label: "All" },
    ...(Object.keys(HEALTH_META) as TPlanHealth[]).map((key) => ({ key, label: HEALTH_META[key].label })),
  ];

  return (
    <div className="flex h-full flex-col overflow-y-auto px-page-x py-5">
      <div className="mb-3 flex items-center gap-1">
        {filters.map((filter) => {
          const count = filter.key === "all" ? data.length : data.filter((row) => row.health === filter.key).length;
          return (
            <button
              key={filter.key}
              type="button"
              aria-pressed={health === filter.key}
              onClick={() => setHealth(filter.key)}
              className={cn("rounded px-2 py-1 text-12 text-tertiary", {
                "bg-layer-1 text-primary": health === filter.key,
              })}
            >
              {filter.label} <span className="text-tertiary">{count}</span>
            </button>
          );
        })}
      </div>
      {data.length === 0 ? (
        <div className="py-16 text-center text-13 text-tertiary">
          No project has a plan yet. Turn on Plan in a project's features.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-md border border-subtle">
          <table className="w-full min-w-[820px] text-13">
            <thead>
              <tr className="border-b border-subtle bg-layer-1 text-left text-12 text-tertiary">
                <th className="px-3 py-2 font-medium">Project</th>
                <th className="w-32 px-3 py-2 font-medium">Health</th>
                <th className="w-32 px-3 py-2 font-medium">Progress</th>
                <th className="w-24 px-3 py-2 font-medium">Overdue</th>
                <th className="w-32 px-3 py-2 font-medium">Last update</th>
                <th className="w-72 px-3 py-2 font-medium">Risk</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.project_id} className="border-b border-subtle last:border-b-0 hover:bg-layer-1">
                  <td className="px-3 py-2">
                    <Link
                      href={`/${workspaceSlug}/projects/${row.project_id}/plan`}
                      className="font-medium text-primary hover:underline"
                    >
                      {row.name}
                    </Link>
                    <div className="text-11 text-tertiary">
                      {row.manager_ids
                        .map((id) => memberName(id))
                        .filter(Boolean)
                        .join(", ") || "No PM"}
                    </div>
                  </td>
                  <td className="px-3 py-2">
                    <HealthChip health={row.health} />
                  </td>
                  <td className="px-3 py-2">
                    <PlanProgress value={row.progress} status={row.progress === 100 ? "completed" : "in_progress"} />
                  </td>
                  <td className={cn("px-3 py-2 text-secondary", { "text-danger-primary": row.overdue > 0 })}>
                    {row.overdue ? `${row.overdue} late` : "0"}
                  </td>
                  <td className={cn("px-3 py-2 text-secondary", { "text-danger-primary": row.stale })}>
                    {row.last_update ? (
                      <Link
                        href={`/${workspaceSlug}/projects/${row.project_id}/plan/updates`}
                        className="hover:underline"
                      >
                        {shortDate(row.last_update)}
                      </Link>
                    ) : (
                      "None"
                    )}
                    {row.stale && " · stale"}
                  </td>
                  <td className="px-3 py-2 text-12 text-secondary">
                    <span className="line-clamp-2">{row.risks || "—"}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
});
