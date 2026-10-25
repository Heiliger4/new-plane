import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ArrowLeft } from "lucide-react";
// plane imports
import { STATE_GROUPS } from "@plane/constants";
import type { TStateGroups } from "@plane/types";
import { Loader } from "@plane/ui";
import { renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
// local imports
import { TeamCycleProgressBar } from "./progress-bar";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string; cycleId: string };

const GROUPS = Object.keys(STATE_GROUPS) as TStateGroups[];

export const TeamspaceCycleDetail = observer(function TeamspaceCycleDetail(props: Props) {
  const { workspaceSlug, projectId, teamspaceId, cycleId } = props;
  const { teamCycleDetailMap, fetchTeamCycle, getTeamspaceById } = useProjectTeamspace();
  const { getProjectById } = useProject();
  const { getStateById } = useProjectState();
  const { getUserDetails } = useMember();
  const project = getProjectById(projectId);
  const version = getTeamspaceById(teamspaceId)?.updated_at;
  const { error } = useSWR(`PROJECT_TEAMSPACE_CYCLE_${teamspaceId}_${cycleId}_${version}`, () =>
    fetchTeamCycle(workspaceSlug, projectId, teamspaceId, cycleId)
  );
  const cycle = teamCycleDetailMap[`${teamspaceId}:${cycleId}`];
  const backHref = `/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}/cycles`;

  if (error)
    return <div className="grid h-full place-items-center text-13 text-secondary">This cycle could not be loaded.</div>;
  if (!cycle)
    return (
      <Loader className="space-y-3 px-page-x py-4">
        <Loader.Item height="80px" />
        <Loader.Item height="240px" />
      </Loader>
    );

  const { distribution } = cycle;

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto flex max-w-[1200px] flex-col gap-6 px-page-x py-6">
        <div>
          <Link
            href={backHref}
            className="mb-2 inline-flex items-center gap-1 text-12 text-tertiary hover:text-primary"
          >
            <ArrowLeft className="h-3 w-3" /> Team cycles
          </Link>
          <h2 className="text-20 font-semibold text-primary">{cycle.name}</h2>
          <p className="text-13 text-tertiary">
            {cycle.start_date ? renderFormattedDate(cycle.start_date) : "No dates"}
            {cycle.end_date ? ` → ${renderFormattedDate(cycle.end_date)}` : ""} · {cycle.total_issues} of{" "}
            {cycle.project_total_issues} work items in this cycle belong to the team
          </p>
        </div>

        <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {[
            { label: "Team work items", value: cycle.total_issues },
            { label: "Completed", value: cycle.completed_issues },
            { label: "Progress", value: `${cycle.progress}%` },
            {
              label: "Estimate points",
              value: `${cycle.completed_estimate_points} / ${cycle.total_estimate_points}`,
            },
          ].map((stat) => (
            <div key={stat.label} className="rounded-lg border border-subtle p-4">
              <p className="text-12 text-tertiary">{stat.label}</p>
              <p className="text-20 font-semibold text-primary">{stat.value}</p>
            </div>
          ))}
        </section>

        <section className="rounded-lg border border-subtle p-4">
          <TeamCycleProgressBar cycle={cycle} />
          <ul className="mt-4 grid grid-cols-2 gap-2 md:grid-cols-5">
            {GROUPS.map((group) => (
              <li key={group} className="flex items-center gap-2 text-12">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: STATE_GROUPS[group].color }} />
                <span className="flex-1 text-secondary">{STATE_GROUPS[group].label}</span>
                <span className="text-primary">{distribution.state_groups[group] ?? 0}</span>
              </li>
            ))}
          </ul>
        </section>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="rounded-lg border border-subtle p-4">
            <h3 className="mb-3 text-14 font-medium text-primary">Team members</h3>
            {distribution.assignees.length === 0 ? (
              <p className="text-13 text-tertiary">No team member has work items in this cycle.</p>
            ) : (
              <ul className="space-y-2">
                {distribution.assignees.map((assignee) => (
                  <li key={assignee.assignee_id} className="flex items-center gap-2 text-13">
                    <ButtonAvatars showTooltip={false} userIds={assignee.assignee_id} />
                    <span className="flex-1 truncate text-primary">
                      {getUserDetails(assignee.assignee_id)?.display_name ?? "Member"}
                    </span>
                    <span className="text-secondary">
                      {assignee.completed}/{assignee.total}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="rounded-lg border border-subtle p-4">
            <h3 className="mb-3 text-14 font-medium text-primary">Labels</h3>
            {distribution.labels.length === 0 ? (
              <p className="text-13 text-tertiary">No labels on team work items in this cycle.</p>
            ) : (
              <ul className="space-y-2">
                {distribution.labels.map((label) => (
                  <li key={label.label_id} className="flex items-center gap-2 text-13">
                    <span className="h-2 w-2 rounded-full" style={{ backgroundColor: label.color }} />
                    <span className="flex-1 truncate text-primary">{label.name}</span>
                    <span className="text-secondary">
                      {label.completed}/{label.total}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <section className="rounded-lg border border-subtle">
          <h3 className="border-b border-subtle px-4 py-3 text-14 font-medium text-primary">
            Team work items ({distribution.work_items.length})
          </h3>
          {distribution.work_items.length === 0 ? (
            <p className="p-4 text-13 text-tertiary">No team work items in this cycle.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-13">
                <thead className="text-left text-12 text-tertiary">
                  <tr>
                    <th className="px-4 py-2 font-medium">Work item</th>
                    <th className="px-4 py-2 font-medium">State</th>
                    <th className="px-4 py-2 font-medium">Priority</th>
                    <th className="px-4 py-2 font-medium">Assignees</th>
                    <th className="px-4 py-2 font-medium">Due date</th>
                  </tr>
                </thead>
                <tbody>
                  {distribution.work_items.map((item) => {
                    const state = item.state_id ? getStateById(item.state_id) : undefined;
                    return (
                      <tr key={item.id} className="border-t border-subtle hover:bg-layer-1">
                        <td className="max-w-[360px] px-4 py-2">
                          <Link
                            href={`/${workspaceSlug}/projects/${projectId}/issues/${item.id}`}
                            className="flex items-center gap-2 truncate text-primary hover:underline"
                          >
                            <span className="flex-shrink-0 text-tertiary">
                              {project?.identifier}-{item.sequence_id}
                            </span>
                            <span className="truncate">{item.name}</span>
                          </Link>
                        </td>
                        <td className="px-4 py-2">
                          <span className="flex items-center gap-1.5 text-secondary">
                            <span
                              className="h-2 w-2 rounded-full"
                              style={{
                                backgroundColor:
                                  state?.color ?? (item.state_group ? STATE_GROUPS[item.state_group].color : undefined),
                              }}
                            />
                            {state?.name ?? (item.state_group ? STATE_GROUPS[item.state_group].label : "-")}
                          </span>
                        </td>
                        <td className="px-4 py-2 text-secondary capitalize">{item.priority ?? "none"}</td>
                        <td className="px-4 py-2">
                          <ButtonAvatars showTooltip={false} userIds={item.assignee_ids} />
                        </td>
                        <td className="px-4 py-2 text-secondary">
                          {item.target_date ? renderFormattedDate(item.target_date) : "-"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
});
