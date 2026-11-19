import { Fragment, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { sortBy } from "lodash-es";
import { ArrowRight, ArrowUpDown, ChevronRight, Crown } from "lucide-react";
// plane imports
import type { IDashboardPerson } from "@plane/types";
import { Avatar, CustomSelect } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// services
import { executiveDashboardService } from "@/services/executive-dashboard.service";
// local imports
import { CompletionBar, EmptyBlock, ErrorBlock, LoadingBlock, Pill, RiskBadges, errorMessage } from "./common";

type TPersonFlag = "idle" | "no_teamspace" | "no_project";

const nameOf = (person: IDashboardPerson) => person.display_name.toLowerCase();

/** No visible project; in a project but nothing open (idle); in no teamspace. A person can have several. */
const personFlags = (person: IDashboardPerson): TPersonFlag[] => {
  const flags: TPersonFlag[] = [];
  if (person.projects.length === 0) flags.push("no_project");
  else if (person.stats.remaining === 0) flags.push("idle");
  // the same rule as Settings, Teamspaces: belonging to a workspace teamspace
  if (!person.global_team) flags.push("no_teamspace");
  return flags;
};

const FLAGS: Record<TPersonFlag, { label: string; className: string }> = {
  idle: { label: "Idle", className: "bg-accent-subtle text-accent-primary" },
  no_teamspace: { label: "No teamspace", className: "bg-layer-1 text-secondary" },
  no_project: { label: "No project", className: "bg-warning-subtle text-warning-primary" },
};

type TFilter = "all" | TPersonFlag;
type TSort = "most_open" | "least_open" | "at_risk" | "lowest_progress" | "name";

const SORTS: { key: TSort; label: string }[] = [
  { key: "most_open", label: "Most open work" },
  { key: "least_open", label: "Least open work" },
  { key: "at_risk", label: "Most overdue and blocked" },
  { key: "lowest_progress", label: "Lowest progress" },
  { key: "name", label: "Name (A to Z)" },
];

/** Everyone's work across all projects: one row per person, expandable to each project they work in. */
export const DashboardPeople = observer(function DashboardPeople(props: {
  workspaceSlug: string;
  onOpenTeamspace: (projectId: string, teamId: string) => void;
  onOpenProject: (projectId: string) => void;
}) {
  const { workspaceSlug, onOpenTeamspace, onOpenProject } = props;
  const [expanded, setExpanded] = useState<string | null>(null);
  const [filter, setFilter] = useState<TFilter>("all");
  const [sort, setSort] = useState<TSort>("most_open");
  const { data, error, mutate } = useSWR(`DASHBOARD_PEOPLE_${workspaceSlug}`, () =>
    executiveDashboardService.getPeople(workspaceSlug)
  );

  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;
  if (data.people.length === 0)
    return <EmptyBlock title="No people yet" description="Workspace members appear here." />;

  const maxOpen = Math.max(1, ...data.people.map((person) => person.stats.remaining));
  const flagsById = new Map(data.people.map((person) => [person.member_id, personFlags(person)]));
  const count = (flag: TPersonFlag) =>
    data.people.filter((person) => flagsById.get(person.member_id)?.includes(flag)).length;
  const visible = data.people.filter((person) => filter === "all" || flagsById.get(person.member_id)?.includes(filter));
  const rows = (() => {
    switch (sort) {
      case "least_open":
        return sortBy(visible, [(person) => person.stats.remaining, (person) => person.stats.total, nameOf]);
      case "at_risk":
        return sortBy(visible, [
          (person) => -(person.stats.overdue + person.stats.blocked),
          (person) => -person.stats.remaining,
          nameOf,
        ]);
      case "lowest_progress":
        // people with no work at all have no progress to compare, so they go last
        return sortBy(visible, [
          (person) => person.stats.completion ?? 101,
          (person) => -person.stats.remaining,
          nameOf,
        ]);
      case "name":
        return sortBy(visible, [nameOf]);
      default:
        return sortBy(visible, [(person) => -person.stats.remaining, (person) => -person.stats.total, nameOf]);
    }
  })();
  const filters: { key: TFilter; label: string; count: number }[] = [
    { key: "all", label: "Everyone", count: data.people.length },
    { key: "idle", label: "Idle", count: count("idle") },
    { key: "no_teamspace", label: "No teamspace", count: count("no_teamspace") },
    { key: "no_project", label: "No project", count: count("no_project") },
  ];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {filters.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setFilter(item.key)}
              className={cn(
                "flex items-center gap-1.5 rounded-full border px-3 py-1 text-12 font-medium transition-colors",
                filter === item.key
                  ? "border-accent-strong bg-accent-subtle text-accent-primary"
                  : "border-subtle text-secondary hover:bg-layer-1"
              )}
            >
              {item.label}
              <span className={cn("text-11", filter === item.key ? "text-accent-primary" : "text-tertiary")}>
                {item.count}
              </span>
            </button>
          ))}
        </div>
        <CustomSelect
          value={sort}
          label={
            <span className="flex items-center gap-1.5">
              <ArrowUpDown className="h-3.5 w-3.5 text-tertiary" />
              {SORTS.find((item) => item.key === sort)?.label}
            </span>
          }
          onChange={(value: TSort) => setSort(value)}
          buttonClassName="rounded-md border border-subtle px-3 py-1.5 text-13"
          optionsClassName="w-60"
          placement="bottom-end"
        >
          {SORTS.map((item) => (
            <CustomSelect.Option key={item.key} value={item.key}>
              {item.label}
            </CustomSelect.Option>
          ))}
        </CustomSelect>
      </div>
      <div className="overflow-x-auto rounded-xl border border-subtle bg-surface-1">
        <table className="w-full min-w-[900px] text-13">
          <thead className="bg-layer-1 text-left text-11 tracking-wide whitespace-nowrap text-tertiary uppercase">
            <tr>
              <th className="px-4 py-2.5 font-medium">Person</th>
              <th className="px-3 py-2.5 font-medium">Teamspaces</th>
              <th className="px-3 py-2.5 font-medium">Open work</th>
              <th className="px-3 py-2.5 text-right font-medium">Done</th>
              <th className="w-60 px-4 py-2.5 font-medium">Progress</th>
              <th className="px-3 py-2.5 font-medium">Attention</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-subtle">
            {rows.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-tertiary">
                  Nobody matches this filter.
                </td>
              </tr>
            )}
            {rows.map((person) => {
              const isOpen = expanded === person.member_id;
              const flags = flagsById.get(person.member_id) ?? [];
              // several projects unfold into one row each; a single project opens straight away
              const canOpen = person.projects.length > 1;
              const onlyProject = person.projects.length === 1 ? person.projects[0] : null;
              const openProject = (projectId: string) => {
                const team = person.teamspaces.find((item) => item.project_id === projectId);
                if (team) onOpenTeamspace(projectId, team.id);
                else onOpenProject(projectId);
              };
              const onRowClick = canOpen
                ? () => setExpanded(isOpen ? null : person.member_id)
                : onlyProject
                  ? () => openProject(onlyProject.project_id)
                  : undefined;
              return (
                <Fragment key={person.member_id}>
                  <tr
                    className={cn("whitespace-nowrap", onRowClick && "cursor-pointer hover:bg-layer-1/50")}
                    onClick={onRowClick}
                    aria-expanded={canOpen ? isOpen : undefined}
                  >
                    <td className="px-4 py-3">
                      <span className="flex items-center gap-2">
                        <ChevronRight
                          className={cn("h-3.5 w-3.5 text-tertiary transition-transform", {
                            "rotate-90": isOpen,
                            invisible: !canOpen,
                          })}
                        />
                        <Avatar name={person.display_name} src={getFileURL(person.avatar_url ?? "")} size="md" />
                        <span className="flex flex-col">
                          <span className="flex items-center gap-1.5">
                            <span className="text-primary">{person.display_name}</span>
                            {flags
                              .filter((flag) => flag !== "no_teamspace")
                              .map((flag) => (
                                <Pill key={flag} className={FLAGS[flag].className}>
                                  {FLAGS[flag].label}
                                </Pill>
                              ))}
                          </span>
                          {person.projects.length > 0 && (
                            <span className="text-11 text-tertiary">
                              {onlyProject ? onlyProject.project_name : `${person.projects.length} projects`}
                            </span>
                          )}
                        </span>
                      </span>
                    </td>
                    <td className="px-3 py-3">
                      <span className="flex max-w-56 flex-wrap gap-1">
                        {person.global_team ? (
                          <Pill className="bg-layer-1 text-secondary">
                            {person.teamspaces.some((team) => team.is_lead) && (
                              <Crown className="mr-1 h-3 w-3 text-warning-primary" />
                            )}
                            {person.global_team.name}
                          </Pill>
                        ) : (
                          <span className="text-12 text-tertiary">None</span>
                        )}
                      </span>
                    </td>
                    <td className="px-3 py-3">
                      <span className="flex items-center gap-2">
                        <span className="w-6 text-right font-medium text-primary">{person.stats.remaining}</span>
                        <span className="h-1.5 w-20 overflow-hidden rounded-full bg-layer-1">
                          <span
                            className="block h-full rounded-full bg-layer-3"
                            style={{ width: `${(person.stats.remaining / maxOpen) * 100}%` }}
                          />
                        </span>
                      </span>
                    </td>
                    <td className="px-3 py-3 text-right text-primary">
                      {person.stats.completed}/{person.stats.total}
                    </td>
                    <td className="px-4 py-3">
                      <CompletionBar stats={person.stats} size="sm" />
                    </td>
                    <td className="px-3 py-3">
                      <RiskBadges stats={person.stats} />
                    </td>
                  </tr>
                  {isOpen &&
                    person.projects.map((project) => {
                      const teams = person.teamspaces.filter((team) => team.project_id === project.project_id);
                      const open = () => openProject(project.project_id);
                      return (
                        <tr
                          key={project.project_id}
                          className="group cursor-pointer bg-layer-1/30 whitespace-nowrap hover:bg-layer-1"
                          onClick={open}
                          title={teams.length ? "Open the teamspace workload" : "Open the project"}
                        >
                          <td className="py-2 pr-3 pl-16 text-12">
                            <span className="flex items-center gap-1.5 font-medium text-primary">
                              {project.project_name}
                              <ArrowRight className="h-3 w-3 text-tertiary opacity-0 transition-opacity group-hover:opacity-100" />
                            </span>
                          </td>
                          <td className="px-3 py-2">
                            <span className="flex max-w-56 flex-wrap gap-1">
                              {teams.length === 0 && <span className="text-12 text-tertiary">No teamspace</span>}
                              {teams.map((team) => (
                                <button
                                  key={team.id}
                                  type="button"
                                  onClick={(event) => {
                                    event.stopPropagation();
                                    onOpenTeamspace(project.project_id, team.id);
                                  }}
                                  className="rounded-sm bg-layer-1 px-1.5 py-0.5 text-11 font-medium text-secondary hover:text-accent-primary"
                                >
                                  {team.name}
                                </button>
                              ))}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-12 text-secondary">
                            {project.stats.total ? `${project.stats.remaining} open` : "No work assigned"}
                          </td>
                          <td className="px-3 py-2 text-right text-12 text-secondary">
                            {project.stats.completed}/{project.stats.total}
                          </td>
                          <td className="px-4 py-2">
                            {project.stats.total > 0 && <CompletionBar stats={project.stats} size="sm" />}
                          </td>
                          <td className="px-3 py-2">
                            <RiskBadges stats={project.stats} />
                          </td>
                        </tr>
                      );
                    })}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
});
