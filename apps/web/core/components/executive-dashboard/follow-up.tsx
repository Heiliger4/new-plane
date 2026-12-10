import type { ReactNode } from "react";
import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { sortBy } from "lodash-es";
import useSWR from "swr";
import { Briefcase, ChevronRight, CircleDot, Clock, Layers, Search, Undo2, User, UserCheck, Users } from "lucide-react";
// plane imports
import { Logo } from "@plane/propel/emoji-icon-picker";
import type { IDashboardDetailedItem } from "@plane/types";
import { Avatar } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { executiveDashboardService } from "@/services/executive-dashboard.service";
// local imports
import { EmptyBlock, ErrorBlock, LoadingBlock, errorMessage } from "./common";
import { PeopleAppliedFilters, PeopleFilterMenu, passesPeopleFilters } from "./people-filter";
import type { TPeopleFilterGroup, TPeopleFilterOption, TPeopleFilterValue } from "./people-filter";

type TColumn<T> = { label: string; className: string; render: (item: T) => ReactNode };

/**
 * People in a cell: each with a larger avatar (it grows on hover) and their name; both open their profile.
 */
const People = observer(function People(props: { ids: string[]; empty: string }) {
  const { workspaceSlug } = useParams();
  const { getUserDetails } = useMember();
  if (props.ids.length === 0) return <span className="text-tertiary">{props.empty}</span>;
  return (
    <span className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5">
      {props.ids.map((id) => {
        const user = getUserDetails(id);
        const name = user?.display_name ?? "Someone";
        return (
          <Link
            key={id}
            href={`/${workspaceSlug?.toString()}/profile/${id}`}
            className="group flex min-w-0 items-center gap-1.5 text-secondary hover:text-primary"
            title={`Open ${name}'s profile`}
          >
            <span className="flex-shrink-0 transition-transform duration-150 group-hover:scale-125">
              <Avatar name={name} src={getFileURL(user?.avatar_url ?? "")} size="md" />
            </span>
            <span className="truncate group-hover:underline">{name}</span>
          </Link>
        );
      })}
    </span>
  );
});

function Modules(props: { modules: IDashboardDetailedItem["modules"] }) {
  if (props.modules.length === 0) return <span className="text-tertiary">No module</span>;
  return <span className="truncate text-secondary">{props.modules.map((module) => module.name).join(", ")}</span>;
}

export function StateBadge(props: { name: string | null; color: string | null }) {
  return (
    <span className="flex min-w-0 items-center gap-1.5 text-secondary">
      <span className="h-2 w-2 flex-shrink-0 rounded-full" style={{ backgroundColor: props.color ?? undefined }} />
      <span className="truncate">{props.name ?? "No state"}</span>
    </span>
  );
}

/** Work items as a table: the work item (a link to it), then the given columns. */
function ItemTable<T extends IDashboardDetailedItem>(props: {
  workspaceSlug: string;
  items: T[];
  columns: TColumn<T>[];
}) {
  const { workspaceSlug, items, columns } = props;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[960px] table-fixed text-13">
        <thead className="text-left text-11 tracking-wide text-tertiary uppercase">
          <tr>
            <th className="px-4 py-2 font-medium">Work item</th>
            {columns.map((column) => (
              <th key={column.label} className={cn("px-3 py-2 font-medium", column.className)}>
                {column.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-subtle">
          {items.map((item) => (
            <tr key={item.id} className="hover:bg-layer-1/50">
              <td className="px-4 py-2.5">
                <Link
                  href={`/${workspaceSlug}/browse/${item.identifier}/`}
                  className="flex min-w-0 gap-2 hover:underline"
                >
                  <span className="font-mono flex-shrink-0 text-12 text-tertiary">{item.identifier}</span>
                  <span className="truncate text-primary">{item.name}</span>
                </Link>
              </td>
              {columns.map((column) => (
                <td key={column.label} className={cn("px-3 py-2.5", column.className)}>
                  {column.render(item)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A project that unfolds when clicked. */
function ProjectAccordion(props: {
  project: { id: string; name: string; logo_props: Record<string, unknown>; total: number };
  countLabel: string;
  countClassName?: string;
  /** opened from the start, e.g. while filters are applied */
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  const { project, countLabel, countClassName, defaultOpen = false, children } = props;
  const [isOpen, setIsOpen] = useState(defaultOpen);
  return (
    <section className="rounded-xl border border-subtle bg-surface-1">
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((open) => !open)}
        className="flex w-full items-center gap-3 rounded-xl px-5 py-4 text-left hover:bg-layer-1/40"
      >
        <ChevronRight className={cn("h-4 w-4 text-tertiary transition-transform", isOpen && "rotate-90")} />
        <span className="grid h-8 w-8 flex-shrink-0 place-items-center rounded-lg bg-layer-1">
          <Logo logo={project.logo_props as never} size={16} />
        </span>
        <span className="min-w-0 flex-1 truncate text-14 font-semibold text-primary">{project.name}</span>
        <span className={cn("text-13 font-medium", countClassName ?? "text-secondary")}>
          {project.total} {countLabel}
        </span>
      </button>
      {isOpen && <div className="border-t border-subtle pb-2">{children}</div>}
    </section>
  );
}

function PageHeader(props: { title: string; description: string }) {
  return (
    <div className="space-y-1">
      <h1 className="text-20 font-semibold text-primary">{props.title}</h1>
      <p className="text-13 text-tertiary">{props.description}</p>
    </div>
  );
}

const byLabel = (options: TPeopleFilterOption[]) => sortBy(options, (option) => option.label.toLowerCase());

/** Days overdue, in the dashboard's own ranges */
const LATENESS: { value: string; label: string; test: (days: number) => boolean }[] = [
  { value: "under_week", label: "Under a week", test: (days) => days < 7 },
  { value: "weeks", label: "1 to 4 weeks", test: (days) => days >= 7 && days <= 30 },
  { value: "over_month", label: "Over a month", test: (days) => days > 30 },
];

/** Every overdue work item, by project: click a project to see its items, most overdue first. */
export const DashboardOverduePage = observer(function DashboardOverduePage(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { getUserDetails } = useMember();
  const [filters, setFilters] = useState<TPeopleFilterValue>({});
  const [search, setSearch] = useState("");
  const { data, error, mutate } = useSWR(`DASHBOARD_OVERDUE_${workspaceSlug}`, () =>
    executiveDashboardService.getOverdue(workspaceSlug)
  );

  type TItem = NonNullable<typeof data>["projects"][number]["items"][number];
  /** each item's values for the filter groups ("none" when it has none) */
  const valuesOf = (item: TItem, projectId: string): Record<string, string[]> => ({
    project: [projectId],
    module: item.modules.map((module) => module.id),
    lateness: LATENESS.filter((range) => range.test(item.days_overdue)).map((range) => range.value),
    assignee: item.assignee_ids,
    team_lead: item.team_lead_ids ?? [],
    state: item.state_name ? [item.state_name] : [],
    teamspace: item.state_teams?.length ? item.state_teams : ["none"],
    sent_back: [item.sent_back ? "yes" : "no"],
  });

  const filterGroups: TPeopleFilterGroup[] = useMemo(() => {
    if (!data) return [];
    const items = data.projects.flatMap((project) => project.items);
    const people = (ids: string[], none: string): TPeopleFilterOption[] => [
      ...byLabel([...new Set(ids)].map((id) => ({ value: id, label: getUserDetails(id)?.display_name ?? "Someone" }))),
      { value: "none", label: none },
    ];
    const modules = new Map(items.flatMap((item) => item.modules.map((module) => [module.id, module.name])));
    const states = new Map(items.filter((item) => item.state_name).map((item) => [item.state_name!, item.state_color]));
    return [
      {
        key: "project",
        label: "Project",
        icon: Briefcase,
        options: data.projects.map((project) => ({ value: project.id, label: project.name })),
      },
      {
        key: "module",
        label: "Module",
        icon: Layers,
        options: [
          ...byLabel([...modules].map(([value, label]) => ({ value, label }))),
          { value: "none", label: "No module" },
        ],
      },
      {
        key: "lateness",
        label: "Days overdue",
        icon: Clock,
        options: LATENESS.map(({ value, label }) => ({ value, label })),
      },
      {
        key: "assignee",
        label: "Assigned to",
        icon: User,
        options: people(
          items.flatMap((item) => item.assignee_ids),
          "Unassigned"
        ),
      },
      {
        key: "team_lead",
        label: "Team lead",
        icon: UserCheck,
        options: people(
          items.flatMap((item) => item.team_lead_ids ?? []),
          "No team lead"
        ),
      },
      {
        key: "state",
        label: "State",
        icon: CircleDot,
        options: byLabel([...states].map(([value, color]) => ({ value, label: value, color: color ?? undefined }))),
      },
      {
        // e.g. QA: what is late in that teamspace's states
        key: "teamspace",
        label: "Late in",
        icon: Users,
        options: [
          ...byLabel(
            [...new Set(items.flatMap((item) => item.state_teams ?? []))].map((value) => ({ value, label: value }))
          ),
          { value: "none", label: "No teamspace" },
        ],
      },
      {
        key: "sent_back",
        label: "Sent back",
        icon: Undo2,
        options: [
          { value: "yes", label: "Sent back" },
          { value: "no", label: "Never sent back" },
        ],
      },
    ];
  }, [data, getUserDetails]);

  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;

  const term = search.trim().toLowerCase();
  const filtering = !!term || Object.values(filters).some((chosen) => chosen.length);
  const projects = data.projects
    .map((project) => {
      const items = project.items.filter(
        (item) =>
          (!term || `${item.identifier} ${item.name}`.toLowerCase().includes(term)) &&
          passesPeopleFilters(filters, valuesOf(item, project.id))
      );
      return { ...project, items, total: items.length };
    })
    .filter((project) => project.items.length);
  const shown = projects.reduce((sum, project) => sum + project.total, 0);

  const columns: TColumn<TItem>[] = [
    { label: "Module", className: "w-[20%]", render: (item) => <Modules modules={item.modules} /> },
    {
      label: "Days overdue",
      className: "w-32",
      render: (item) => (
        <span className={cn("font-medium", item.days_overdue >= 7 ? "text-danger-primary" : "text-primary")}>
          {item.days_overdue} day{item.days_overdue === 1 ? "" : "s"}
        </span>
      ),
    },
    {
      label: "Assigned to",
      className: "w-[20%]",
      render: (item) => <People ids={item.assignee_ids} empty="Unassigned" />,
    },
    {
      label: "Team lead",
      className: "w-[16%]",
      render: (item) => <People ids={item.team_lead_ids ?? []} empty="—" />,
    },
    {
      label: "State",
      className: "w-40",
      render: (item) => <StateBadge name={item.state_name} color={item.state_color} />,
    },
    {
      label: "Sent back",
      className: "w-24",
      render: (item) =>
        item.sent_back ? (
          <span className="font-medium text-warning-primary">{item.sent_back}×</span>
        ) : (
          <span className="text-tertiary">—</span>
        ),
    },
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Overdue work items"
        description={`${data.total} work item${data.total === 1 ? "" : "s"} past due in ${data.projects.length} project${data.projects.length === 1 ? "" : "s"}. Click a project to see them.`}
      />
      {data.projects.length === 0 ? (
        <EmptyBlock title="Nothing is overdue" description="No open work item is past its due date." />
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex w-72 items-center gap-1.5 rounded-md border border-subtle bg-layer-1 px-2 py-1.5">
              <Search className="h-3.5 w-3.5 text-tertiary" />
              <input
                className="w-full bg-transparent text-13 text-primary outline-none placeholder:text-placeholder"
                placeholder="Search work items"
                value={search}
                aria-label="Search work items"
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="flex items-center gap-3">
              {filtering && (
                <span className="text-13 text-tertiary">
                  {shown} of {data.total}
                </span>
              )}
              <PeopleFilterMenu groups={filterGroups} value={filters} onChange={setFilters} />
            </div>
          </div>
          <PeopleAppliedFilters groups={filterGroups} value={filters} onChange={setFilters} />
          {projects.length === 0 ? (
            <EmptyBlock title="No matches" description="No overdue work item matches these filters." />
          ) : (
            projects.map((project) => (
              <ProjectAccordion
                // opened while filtering, so the matches show
                key={`${project.id}-${filtering ? "filtered" : "all"}`}
                project={project}
                countLabel="overdue"
                countClassName="text-danger-primary"
                defaultOpen={filtering}
              >
                <ItemTable workspaceSlug={workspaceSlug} items={project.items} columns={columns} />
              </ProjectAccordion>
            ))
          )}
        </>
      )}
    </div>
  );
});

/**
 * Work on hold, by project: click a project to see its Internal On Hold, 3rd Party On Hold and Parked states, each
 * with its work items.
 */
export const DashboardOnHoldPage = observer(function DashboardOnHoldPage(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, error, mutate } = useSWR(`DASHBOARD_ON_HOLD_${workspaceSlug}`, () =>
    executiveDashboardService.getOnHold(workspaceSlug)
  );
  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;

  const columns: TColumn<IDashboardDetailedItem>[] = [
    { label: "Module", className: "w-[25%]", render: (item) => <Modules modules={item.modules} /> },
    {
      label: "Assigned to",
      className: "w-[30%]",
      render: (item) => <People ids={item.assignee_ids} empty="Unassigned" />,
    },
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Work on hold"
        description={`${data.total} work item${data.total === 1 ? "" : "s"} on hold in ${data.projects.length} project${data.projects.length === 1 ? "" : "s"}. Click a project to see them by state.`}
      />
      {data.projects.length === 0 ? (
        <EmptyBlock title="Nothing is on hold" description="No work item is in an On Hold state." />
      ) : (
        data.projects.map((project) => (
          <ProjectAccordion key={project.id} project={project} countLabel="on hold">
            <div className="space-y-1">
              {project.sections.map((section) => (
                <div key={section.key}>
                  <p className="flex items-center gap-2 px-4 pt-3 pb-1 text-13 font-medium text-primary">
                    <StateBadge name={section.name} color={section.color} />
                    <span className="text-tertiary">{section.items.length}</span>
                  </p>
                  {section.items.length ? (
                    <ItemTable workspaceSlug={workspaceSlug} items={section.items} columns={columns} />
                  ) : (
                    <p className="px-4 pb-2 text-12 text-tertiary">None</p>
                  )}
                </div>
              ))}
            </div>
          </ProjectAccordion>
        ))
      )}
    </div>
  );
});
