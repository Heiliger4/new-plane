import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Building2, CalendarClock, Crown, Layers, Search, UserRound, Users, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { Avatar, EModalPosition, EModalWidth, Loader, ModalCore } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// components
import { MemberPictureButton } from "@/components/core/profile-picture-viewer";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import type { TDeadlineMetrics, TDeadlineStats } from "@/services/deadline.service";
import { deadlineService } from "@/services/deadline.service";
// local
import { STATUS_LABEL } from "./labels";

const LEVEL_ICON: Record<string, LucideIcon> = {
  directors: Building2,
  ctos: Crown,
  team_leads: Users,
  developers: UserRound,
};

function PeopleModal(props: {
  workspaceSlug: string;
  title: string;
  icon: LucideIcon;
  memberIds: string[];
  roleOf: (memberId: string) => string[];
  onClose: () => void;
}) {
  const { workspaceSlug, title, icon: Icon, memberIds, roleOf, onClose } = props;
  const { getUserDetails } = useMember();
  const [query, setQuery] = useState("");
  const people = memberIds
    .map((id) => getUserDetails(id))
    .filter((user): user is NonNullable<typeof user> => !!user)
    .map((user) => ({
      user,
      name: [user.first_name, user.last_name].filter(Boolean).join(" ") || user.display_name,
      roles: roleOf(user.id),
    }));
  // a fresh array from map, so sorting it in place is safe (toSorted is newer than the build target)
  // oxlint-disable-next-line unicorn/no-array-sort
  people.sort((a, b) => a.name.localeCompare(b.name));
  const needle = query.trim().toLowerCase();
  const shown = needle
    ? people.filter(({ user, name, roles }) =>
        [name, user.display_name, user.email, ...roles].some((text) => text?.toLowerCase().includes(needle))
      )
    : people;

  return (
    <ModalCore isOpen handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XXL}>
      <div className="flex items-center gap-3 border-b border-subtle px-5 py-4">
        <span className="flex size-9 items-center justify-center rounded-lg bg-accent-subtle">
          <Icon className="size-4 text-accent-primary" />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-15 font-medium text-primary">{title}</h3>
          <p className="text-12 text-tertiary">
            {memberIds.length} {memberIds.length === 1 ? "person" : "people"} · click a picture to enlarge it
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="rounded-md p-1.5 text-tertiary hover:bg-layer-1 hover:text-primary"
        >
          <X className="size-4" />
        </button>
      </div>
      {people.length > 6 && (
        <div className="border-b border-subtle px-5 py-3">
          <div className="flex items-center gap-2 rounded-md border border-subtle bg-surface-1 px-2.5">
            <Search className="size-3.5 text-tertiary" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search by name, email or role"
              aria-label="Search people"
              className="w-full bg-transparent py-1.5 text-13 text-primary outline-none placeholder:text-placeholder"
            />
          </div>
        </div>
      )}
      <div className="max-h-[60vh] overflow-y-auto p-3">
        {shown.length === 0 ? (
          <p className="px-2 py-8 text-center text-13 text-tertiary">
            {people.length === 0 ? "Nobody yet." : "Nobody matches your search."}
          </p>
        ) : (
          <ul className="grid gap-1 sm:grid-cols-2">
            {shown.map(({ user, name, roles }) => (
              <li
                key={user.id}
                className="flex items-center gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-layer-1"
              >
                <MemberPictureButton memberId={user.id} subtitle={roles.join(" · ") || undefined}>
                  <Avatar name={user.display_name} src={getFileURL(user.avatar_url)} size={36} />
                </MemberPictureButton>
                <span className="min-w-0 flex-1">
                  <Link
                    href={`/${workspaceSlug}/profile/${user.id}`}
                    className="block truncate text-13 font-medium text-primary hover:underline"
                  >
                    {name}
                  </Link>
                  <span className="block truncate text-11 text-tertiary">{user.email || `@${user.display_name}`}</span>
                </span>
                {roles.length > 0 && (
                  <span className="flex flex-shrink-0 flex-wrap justify-end gap-1">
                    {roles.map((role) => (
                      <span
                        key={role}
                        className="rounded-sm bg-layer-2 px-1.5 py-0.5 text-10 font-medium whitespace-nowrap text-secondary"
                      >
                        {role}
                      </span>
                    ))}
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </ModalCore>
  );
}

/** The organisation cards: everyone, the number of levels, and each level's people (a card opens its list). */
function OrganizationCards(props: { workspaceSlug: string; organization: TDeadlineMetrics["organization"] }) {
  const { workspaceSlug, organization } = props;
  const [open, setOpen] = useState<{ title: string; ids: string[]; icon: LucideIcon } | null>(null);
  const singular: Record<string, string> = {
    directors: "Director",
    ctos: "CTO",
    team_leads: "Team Lead",
    developers: "Developer",
  };
  const roleOf = (memberId: string) =>
    organization.categories
      .filter((category) => category.member_ids.includes(memberId))
      .map((category) => singular[category.key] ?? category.label);
  // everyone (admins and other roles included), not only the people in a level
  const everyone =
    organization.member_ids ?? Array.from(new Set(organization.categories.flatMap((category) => category.member_ids)));
  const cards = [
    { key: "total", label: "Total employees", count: organization.total_employees, icon: Users, ids: everyone },
    { key: "levels", label: "Organizational levels", count: organization.levels, icon: Layers, ids: null },
    ...organization.categories.map((category) => ({
      key: category.key,
      label: category.label,
      count: category.count,
      icon: LEVEL_ICON[category.key] ?? UserRound,
      ids: category.member_ids,
    })),
  ];
  return (
    <>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {cards.map((card) => {
          const content = (
            <>
              <card.icon className="size-4 text-tertiary" />
              <p className="mt-2 text-20 font-semibold text-primary">{card.count}</p>
              <p className="text-12 text-tertiary">{card.label}</p>
            </>
          );
          return card.ids ? (
            <button
              key={card.key}
              type="button"
              onClick={() => setOpen({ title: card.label, ids: card.ids!, icon: card.icon })}
              className="rounded-xl border border-subtle bg-surface-1 p-4 text-left hover:bg-layer-1"
            >
              {content}
            </button>
          ) : (
            <div key={card.key} className="rounded-xl border border-subtle bg-surface-1 p-4">
              {content}
            </div>
          );
        })}
      </div>
      {open && (
        <PeopleModal
          workspaceSlug={workspaceSlug}
          title={open.title}
          icon={open.icon}
          memberIds={open.ids}
          roleOf={roleOf}
          onClose={() => setOpen(null)}
        />
      )}
    </>
  );
}

const rateTone = (rate: number | null) =>
  rate === null
    ? "text-tertiary"
    : rate >= 80
      ? "text-success-primary"
      : rate >= 60
        ? "text-warning-primary"
        : "text-danger-primary";

function StatsTable(props: { title: string; rows: (TDeadlineStats & { name: string; id?: string })[] }) {
  const { title, rows } = props;
  return (
    <div className="overflow-hidden rounded-xl border border-subtle bg-surface-1">
      <p className="border-b border-subtle px-4 py-2.5 text-13 font-medium text-primary">{title}</p>
      {rows.length === 0 ? (
        <p className="px-4 py-6 text-center text-12 text-tertiary">Nothing delivered or delayed in this period.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-left text-12">
            <thead className="text-11 text-tertiary">
              <tr>
                <th className="px-4 py-2 font-medium">Name</th>
                <th className="px-2 py-2 font-medium">On time</th>
                <th className="px-2 py-2 font-medium">Delivered</th>
                <th className="px-2 py-2 font-medium">Open cases</th>
                <th className="px-2 py-2 font-medium">Justified</th>
                <th className="px-2 py-2 font-medium">Unjustified</th>
                <th className="px-2 py-2 font-medium">Avg days late</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id ?? row.name} className="border-t border-subtle">
                  <td className="px-4 py-2 text-primary">{row.name || "—"}</td>
                  <td className={cn("px-2 py-2 font-medium", rateTone(row.on_time_rate))}>
                    {row.on_time_rate === null ? "—" : `${row.on_time_rate}%`}
                  </td>
                  <td className="px-2 py-2 text-secondary">{row.delivered}</td>
                  <td className="px-2 py-2 text-secondary">{row.open_cases}</td>
                  <td className="px-2 py-2 text-success-primary">{row.justified}</td>
                  <td className="px-2 py-2 text-danger-primary">{row.unjustified}</td>
                  <td className="px-2 py-2 text-secondary">{row.average_days_late}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/** Dashboard → Deadlines: the organisation, on-time delivery and delay cases per person, teamspace and project. */
export const DeadlineDashboard = observer(function DeadlineDashboard(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, error } = useSWR(`DEADLINE_METRICS_${workspaceSlug}`, () => deadlineService.metrics(workspaceSlug));
  if (error) {
    return (
      <p className="rounded-xl border border-subtle bg-layer-1 px-4 py-6 text-center text-13 text-tertiary">
        Only admins, directors, CTOs and project leads see the deadline metrics.
      </p>
    );
  }
  if (!data) {
    return (
      <Loader className="space-y-3">
        <Loader.Item height="96px" />
        <Loader.Item height="220px" />
      </Loader>
    );
  }
  const { metrics, organization } = data;
  const totals = metrics.totals;
  const openCases = Object.values(metrics.cases_by_step).reduce((sum, count) => sum + (count ?? 0), 0);
  const tiles = [
    {
      label: "Delivered on time",
      value: totals.on_time_rate === null ? "—" : `${totals.on_time_rate}%`,
      hint: `${totals.on_time} of ${totals.delivered} in the last ${metrics.window_days} days`,
      tone: rateTone(totals.on_time_rate),
    },
    {
      label: "Overdue now",
      value: String(totals.overdue_now),
      hint: "Open work items past their due date",
      tone: "text-danger-primary",
    },
    {
      label: "Open delay cases",
      value: String(openCases),
      hint: "Waiting for a justification or approval",
      tone: "text-warning-primary",
    },
    {
      label: "Justified / unjustified",
      value: `${totals.justified} / ${totals.unjustified}`,
      hint: "Decided delay cases",
      tone: "text-primary",
    },
    {
      label: "Average days late",
      value: String(totals.average_days_late),
      hint: "Across delay cases",
      tone: "text-primary",
    },
  ];

  return (
    <div className="flex flex-col gap-5">
      <OrganizationCards workspaceSlug={workspaceSlug} organization={organization} />
      {!data.enabled && (
        <p className="rounded-lg border border-subtle bg-layer-1 px-3 py-2 text-12 text-tertiary">
          Deadline approvals are off: no delay cases are opened. Admins switch them on in Settings, Notifications.
        </p>
      )}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-xl border border-subtle bg-surface-1 p-4">
            <p className="text-12 text-tertiary">{tile.label}</p>
            <p className={cn("mt-1 text-20 font-semibold", tile.tone)}>{tile.value}</p>
            <p className="text-11 text-tertiary">{tile.hint}</p>
          </div>
        ))}
      </div>
      {openCases > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-subtle bg-surface-1 px-4 py-3">
          <CalendarClock className="size-4 text-tertiary" />
          {Object.entries(metrics.cases_by_step).map(([status, count]) => (
            <span key={status} className="rounded-sm bg-layer-1 px-2 py-0.5 text-12 text-secondary">
              {STATUS_LABEL[status as keyof typeof STATUS_LABEL] ?? status}:{" "}
              <span className="font-medium">{count}</span>
            </span>
          ))}
          <Link
            href={`/${workspaceSlug}/approvals?tab=all`}
            className="ml-auto text-12 text-accent-primary hover:underline"
          >
            Open all cases
          </Link>
        </div>
      )}
      <StatsTable title="Employees" rows={metrics.by_person} />
      <div className="grid gap-5 xl:grid-cols-2">
        <StatsTable title="Teams" rows={metrics.by_teamspace} />
        <StatsTable title="Projects" rows={metrics.by_project} />
      </div>
      {metrics.approver_turnaround.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-subtle bg-surface-1">
          <p className="border-b border-subtle px-4 py-2.5 text-13 font-medium text-primary">How long approvers take</p>
          <ul>
            {metrics.approver_turnaround.map((row) => (
              <li
                key={row.id}
                className="flex items-center justify-between border-t border-subtle px-4 py-2 text-12 first:border-t-0"
              >
                <span className="text-primary">{row.name}</span>
                <span className="text-secondary">
                  {row.average_hours} h on average · {row.decisions} decision{row.decisions === 1 ? "" : "s"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
});
