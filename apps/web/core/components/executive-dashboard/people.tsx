import { Fragment, useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR, { preload } from "swr";
import { sortBy, uniqBy } from "lodash-es";
import { AlertTriangle, ArrowUpDown, Briefcase, ChevronRight, Crown, UserCog, Users } from "lucide-react";
// plane imports
import type { IDashboardPerson } from "@plane/types";
import { Avatar, CustomSelect, Loader } from "@plane/ui";
import { cn, getFileURL, renderFormattedDate } from "@plane/utils";
// services
import { executiveDashboardService } from "@/services/executive-dashboard.service";
// local imports
import { CompletionBar, EmptyBlock, ErrorBlock, LoadingBlock, Pill, RiskBadges, errorMessage } from "./common";
import { StateBadge } from "./follow-up";
import { PeopleAppliedFilters, PeopleFilterMenu, passesPeopleFilters } from "./people-filter";
import type { TPeopleFilterGroup, TPeopleFilterOption, TPeopleFilterValue } from "./people-filter";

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

type TPeopleGroup = "members" | "management";
type TSort = "most_open" | "least_open" | "at_risk" | "lowest_progress" | "name";

const SORTS: { key: TSort; label: string }[] = [
  { key: "most_open", label: "Most open work" },
  { key: "least_open", label: "Least open work" },
  { key: "at_risk", label: "Most overdue and blocked" },
  { key: "lowest_progress", label: "Lowest progress" },
  { key: "name", label: "Name (A to Z)" },
];

const DAY = 24 * 60 * 60 * 1000;

/** "3 days late" for an overdue item, from its due date. */
const lateBy = (targetDate: string) => {
  const days = Math.max(1, Math.round((Date.now() - new Date(targetDate).getTime()) / DAY));
  return `${days} day${days === 1 ? "" : "s"} late`;
};

// the order state groups appear in on boards
const GROUP_ORDER = ["backlog", "unstarted", "started", "on_hold", "completed"];

const personRowId = (memberId: string) => `dashboard-person-${memberId}`;
const personItemsKey = (memberId: string) => `DASHBOARD_PERSON_ITEMS_${memberId}`;
const fetchPersonItems = (workspaceSlug: string, memberId: string) => () =>
  executiveDashboardService.getPersonItems(workspaceSlug, memberId);

/**
 * A person's work items, shown when their row unfolds: grouped by project, then by state. The projects they belong to
 * with nothing assigned in them follow, so the people who staff projects see every project a person is on.
 */
function PersonItems(props: {
  workspaceSlug: string;
  memberId: string;
  memberProjects: { project_id: string; project_name: string }[];
}) {
  const { workspaceSlug, memberId, memberProjects } = props;
  const { data, error } = useSWR(personItemsKey(memberId), fetchPersonItems(workspaceSlug, memberId));
  // a project card picked above the table narrows it to that project
  const [pickedProject, setPickedProject] = useState<string | null>(null);
  if (error) return <p className="px-4 py-3 text-12 text-danger-primary">{errorMessage(error) ?? "Couldn't load."}</p>;
  if (!data)
    return (
      <Loader className="space-y-2 p-3">
        <Loader.Item height="36px" />
        <Loader.Item height="36px" />
      </Loader>
    );
  const withWork = new Set(data.items.map((item) => item.project_id));
  const idleProjects = sortBy(
    memberProjects.filter((project) => !withWork.has(project.project_id)),
    (project) => project.project_name.toLowerCase()
  );
  if (data.items.length === 0 && idleProjects.length === 0)
    return <p className="px-4 py-3 text-12 text-tertiary">No work items assigned and in no project.</p>;

  // one card per project they're on: their open, overdue and done work there
  const projectCards = sortBy(
    [
      ...Object.values(
        data.items.reduce<Record<string, { id: string; name: string; open: number; overdue: number; done: number }>>(
          (cards, item) => {
            const card = (cards[item.project_id] ??= {
              id: item.project_id,
              name: item.project_name,
              open: 0,
              overdue: 0,
              done: 0,
            });
            if (item.is_done) card.done += 1;
            else card.open += 1;
            if (item.is_overdue) card.overdue += 1;
            return cards;
          },
          {}
        )
      ),
      ...idleProjects.map((project) => ({
        id: project.project_id,
        name: project.project_name,
        open: 0,
        overdue: 0,
        done: 0,
      })),
    ],
    (card) => card.name.toLowerCase()
  );
  const shownItems = pickedProject ? data.items.filter((item) => item.project_id === pickedProject) : data.items;
  const shownIdle = pickedProject
    ? idleProjects.filter((project) => project.project_id === pickedProject)
    : idleProjects;

  const items = sortBy(shownItems, [
    (item) => item.project_name.toLowerCase(),
    (item) => GROUP_ORDER.indexOf(item.state_group ?? ""),
    (item) => item.state_name ?? "",
    (item) => item.target_date ?? "9999",
    (item) => item.identifier,
  ]);

  return (
    <div className="space-y-3">
      {/* the projects at a glance; a click shows only that project's work below (again to show all) */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
        {projectCards.map((card) => {
          const picked = pickedProject === card.id;
          return (
            <button
              key={card.id}
              type="button"
              onClick={() => setPickedProject(picked ? null : card.id)}
              aria-pressed={picked}
              className={cn(
                "space-y-1.5 rounded-lg border bg-surface-1 px-3 py-2.5 text-left transition-colors hover:bg-layer-1",
                picked ? "border-accent-strong ring-1 ring-accent-strong" : "border-subtle"
              )}
            >
              <p className="truncate text-13 font-semibold text-primary" title={card.name}>
                {card.name}
              </p>
              <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-11 text-secondary">
                {card.open + card.done === 0 ? (
                  <span className="text-tertiary">Member · no work yet</span>
                ) : (
                  <>
                    <span>
                      <span className="font-semibold text-primary">{card.open}</span> open
                    </span>
                    <span>
                      <span className="font-semibold text-primary">{card.done}</span> done
                    </span>
                    {card.overdue > 0 && (
                      <span className="rounded-full bg-danger-subtle px-1.5 font-medium text-danger-primary">
                        {card.overdue} overdue
                      </span>
                    )}
                  </>
                )}
              </p>
            </button>
          );
        })}
      </div>
      <div className="overflow-hidden rounded-lg border border-subtle bg-surface-1">
        <table className="w-full table-fixed text-12">
          <thead className="bg-layer-1/60 text-left text-11 tracking-wide text-tertiary uppercase">
            <tr>
              <th className="w-[18%] px-4 py-2 font-medium">Project</th>
              <th className="w-[17%] px-3 py-2 font-medium">State</th>
              <th className="px-3 py-2 font-medium">Work item</th>
              <th className="w-[16%] px-3 py-2 font-medium">Module</th>
              <th className="w-36 px-4 py-2 text-right font-medium">Due</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, index) => {
              const previous = items[index - 1];
              const newProject = !previous || previous.project_id !== item.project_id;
              const newState = newProject || previous.state_name !== item.state_name;
              return (
                <tr
                  key={item.id}
                  className={cn(
                    "border-subtle hover:bg-layer-1",
                    index > 0 && (newProject ? "border-t-2" : "border-t")
                  )}
                >
                  {/* a project and a state are named once, at the top of their group */}
                  <td className="truncate px-4 py-2.5 font-medium text-primary">
                    {newProject ? item.project_name : ""}
                  </td>
                  <td className="px-3 py-2.5">
                    {newState && <StateBadge name={item.state_name} color={item.state_color} />}
                  </td>
                  <td className="px-3 py-2.5">
                    <Link
                      href={`/${workspaceSlug}/browse/${item.identifier}/`}
                      className="flex min-w-0 items-baseline gap-2 hover:underline"
                    >
                      <span className="font-mono flex-shrink-0 text-11 text-tertiary">{item.identifier}</span>
                      <span className={cn("truncate", item.is_done ? "text-tertiary line-through" : "text-primary")}>
                        {item.name}
                      </span>
                    </Link>
                  </td>
                  <td className="truncate px-3 py-2.5 text-secondary">
                    {item.modules.length ? item.modules.map((module) => module.name).join(", ") : "—"}
                  </td>
                  <td className="px-4 py-2.5 text-right whitespace-nowrap">
                    {item.is_overdue && item.target_date ? (
                      <span
                        className="rounded-full bg-danger-subtle px-2 py-0.5 font-medium text-danger-primary"
                        title={`Due ${renderFormattedDate(item.target_date)}`}
                      >
                        {lateBy(item.target_date)}
                      </span>
                    ) : item.target_date ? (
                      <span className="text-secondary">{renderFormattedDate(item.target_date)}</span>
                    ) : (
                      <span className="text-tertiary">—</span>
                    )}
                  </td>
                </tr>
              );
            })}
            {shownIdle.map((project, index) => (
              <tr
                key={project.project_id}
                className={cn("border-subtle", (index > 0 || items.length > 0) && "border-t-2")}
              >
                <td className="truncate px-4 py-2.5 font-medium text-primary">{project.project_name}</td>
                <td colSpan={4} className="px-3 py-2.5 text-tertiary italic">
                  Member · no work items assigned here yet
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Everyone's work across all projects: one row per person, unfolding to their work items. */
export const DashboardPeople = observer(function DashboardPeople(props: {
  workspaceSlug: string;
  /** opened from "Needs your attention": this person starts unfolded to their work items and is scrolled to */
  openMemberId?: string | null;
}) {
  const { workspaceSlug, openMemberId } = props;
  // several people can be open at once, so opening one never collapses another under the pointer
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(openMemberId ? [openMemberId] : []));
  const toggle = (memberId: string) =>
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(memberId)) next.delete(memberId);
      else next.add(memberId);
      return next;
    });
  const [filters, setFilters] = useState<TPeopleFilterValue>({});
  const [sort, setSort] = useState<TSort>("most_open");
  // Members (the Member role), or Management: everyone above them (admins, the C-Suite, directors)
  const [group, setGroup] = useState<TPeopleGroup>("members");
  const members = useSWR(`DASHBOARD_PEOPLE_${workspaceSlug}`, () => executiveDashboardService.getPeople(workspaceSlug));
  const management = useSWR(`DASHBOARD_PEOPLE_MANAGEMENT_${workspaceSlug}`, () =>
    executiveDashboardService.getPeople(workspaceSlug, "management")
  );
  const { data, error, mutate } = group === "members" ? members : management;
  const isLoaded = !!data;
  useEffect(() => {
    if (openMemberId && isLoaded)
      document.getElementById(personRowId(openMemberId))?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [openMemberId, isLoaded]);

  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;
  const groups: { key: TPeopleGroup; label: string; count: number | undefined }[] = [
    { key: "members", label: "Members", count: members.data?.people.length },
    { key: "management", label: "Management", count: management.data?.people.length },
  ];
  const chip = (active: boolean) =>
    cn(
      "flex items-center gap-1.5 rounded-full border px-3 py-1 text-12 font-medium transition-colors",
      active
        ? "border-accent-strong bg-accent-subtle text-accent-primary"
        : "border-subtle text-secondary hover:bg-layer-1"
    );
  const groupChips = groups.map((item) => (
    <button
      key={item.key}
      type="button"
      onClick={() => {
        setGroup(item.key);
        setFilters({});
      }}
      aria-pressed={group === item.key}
      className={chip(group === item.key)}
    >
      {item.label}
      {item.count !== undefined && (
        <span className={cn("text-11", group === item.key ? "text-accent-primary" : "text-tertiary")}>
          {item.count}
        </span>
      )}
    </button>
  ));
  if (data.people.length === 0)
    return (
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-1.5">{groupChips}</div>
        <EmptyBlock
          title="No people yet"
          description={
            group === "members" ? "Workspace members appear here." : "Admins, the C-Suite and directors appear here."
          }
        />
      </div>
    );

  const maxOpen = Math.max(1, ...data.people.map((person) => person.stats.remaining));
  // the management aren't measured by open work, so "Idle" never applies to them
  const flagsById = new Map(
    data.people.map((person) => [
      person.member_id,
      personFlags(person).filter((flag) => group === "members" || flag !== "idle"),
    ])
  );
  // what each person is filtered by: their teamspace, projects, role, and what needs attention
  const filterValues = (person: IDashboardPerson): Record<string, string[]> => ({
    teamspace: person.global_team ? [person.global_team.id] : [],
    project: person.projects.map((project) => project.project_id),
    role: person.role ? [person.role] : [],
    attention: [
      ...(flagsById.get(person.member_id) ?? []),
      ...(person.stats.overdue > 0 ? ["overdue"] : []),
      ...(person.stats.blocked > 0 ? ["blocked"] : []),
    ],
  });
  const uniq = (options: TPeopleFilterOption[]) => sortBy(uniqBy(options, "value"), (o) => o.label.toLowerCase());
  const filterGroups: TPeopleFilterGroup[] = [
    {
      key: "teamspace",
      label: "Teamspace",
      icon: Users,
      options: [
        ...uniq(
          data.people.flatMap((p) => (p.global_team ? [{ value: p.global_team.id, label: p.global_team.name }] : []))
        ),
        { value: "none", label: "No teamspace" },
      ],
    },
    {
      key: "project",
      label: "Project",
      icon: Briefcase,
      options: [
        ...uniq(data.people.flatMap((p) => p.projects.map((pr) => ({ value: pr.project_id, label: pr.project_name })))),
        { value: "none", label: "No project" },
      ],
    },
    {
      key: "role",
      label: "Role",
      icon: UserCog,
      options: uniq(data.people.flatMap((p) => (p.role ? [{ value: p.role, label: p.role }] : []))),
    },
    {
      key: "attention",
      label: "Attention",
      icon: AlertTriangle,
      options: [
        ...(group === "members" ? [{ value: "idle", label: "Idle" }] : []),
        { value: "overdue", label: "Overdue" },
        { value: "blocked", label: "Blocked" },
        { value: "no_project", label: "No project" },
        { value: "no_teamspace", label: "No teamspace" },
      ],
    },
  ].filter((g) => g.options.length > 0);
  const visible = data.people.filter((person) => passesPeopleFilters(filters, filterValues(person)));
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
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">{groupChips}</div>
        <div className="flex items-center gap-2">
          <PeopleFilterMenu groups={filterGroups} value={filters} onChange={setFilters} />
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
      </div>
      <PeopleAppliedFilters groups={filterGroups} value={filters} onChange={setFilters} />
      <div className="overflow-x-auto rounded-xl border border-subtle bg-surface-1">
        {/* fixed column widths, so opening a row never resizes the columns */}
        <table className="w-full min-w-[960px] table-fixed text-13">
          <thead className="bg-layer-1 text-left text-11 tracking-wide whitespace-nowrap text-tertiary uppercase">
            <tr>
              <th className="w-[24%] px-4 py-2.5 font-medium">Person</th>
              <th className="w-[16%] px-3 py-2.5 font-medium">Teamspaces</th>
              <th className="w-[14%] px-3 py-2.5 font-medium">Open work</th>
              <th className="w-20 px-3 py-2.5 text-right font-medium">Done</th>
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
              const isOpen = expanded.has(person.member_id);
              const flags = flagsById.get(person.member_id) ?? [];
              // anyone with work unfolds to it, even a single work item
              const canOpen = person.stats.total > 0;
              return (
                <Fragment key={person.member_id}>
                  <tr
                    id={personRowId(person.member_id)}
                    className={cn("whitespace-nowrap", canOpen && "cursor-pointer hover:bg-layer-1/50")}
                    onClick={canOpen ? () => toggle(person.member_id) : undefined}
                    // start loading their work items on hover, so the row opens with them already there
                    onMouseEnter={
                      canOpen
                        ? () =>
                            void preload(
                              personItemsKey(person.member_id),
                              fetchPersonItems(workspaceSlug, person.member_id)
                            )
                        : undefined
                    }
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
                        <span className="truncate text-primary">{person.display_name}</span>
                        {/* the management: what they are in the workspace (Admin, Director, C-Suite...) */}
                        {group === "management" && person.workspace_role && (
                          <Pill className="border border-accent-subtle bg-accent-subtle/60 text-accent-primary">
                            {person.workspace_role}
                          </Pill>
                        )}
                        {flags
                          .filter((flag) => flag !== "no_teamspace")
                          .map((flag) => (
                            <Pill key={flag} className={FLAGS[flag].className}>
                              {FLAGS[flag].label}
                            </Pill>
                          ))}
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
                      <div className="flex flex-wrap items-center gap-1.5">
                        <RiskBadges stats={person.stats} />
                        {!!person.sent_back && (
                          <span className="rounded-sm bg-warning-subtle px-1.5 py-0.5 text-11 font-medium text-warning-primary">
                            Sent back {person.sent_back}×
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                  {isOpen && (
                    <tr className="bg-layer-1/40">
                      <td colSpan={6} className="py-3 pr-4 pl-14">
                        <PersonItems
                          workspaceSlug={workspaceSlug}
                          memberId={person.member_id}
                          memberProjects={person.projects}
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
    </div>
  );
});
