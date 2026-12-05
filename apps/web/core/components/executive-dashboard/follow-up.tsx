import type { ReactNode } from "react";
import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { ChevronRight } from "lucide-react";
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
  children: ReactNode;
}) {
  const { project, countLabel, countClassName, children } = props;
  const [isOpen, setIsOpen] = useState(false);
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

/** Every overdue work item, by project: click a project to see its items, most overdue first. */
export const DashboardOverduePage = observer(function DashboardOverduePage(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, error, mutate } = useSWR(`DASHBOARD_OVERDUE_${workspaceSlug}`, () =>
    executiveDashboardService.getOverdue(workspaceSlug)
  );
  if (error) return <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />;
  if (!data) return <LoadingBlock />;

  type TItem = (typeof data.projects)[number]["items"][number];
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
        data.projects.map((project) => (
          <ProjectAccordion
            key={project.id}
            project={project}
            countLabel="overdue"
            countClassName="text-danger-primary"
          >
            <ItemTable workspaceSlug={workspaceSlug} items={project.items} columns={columns} />
          </ProjectAccordion>
        ))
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
