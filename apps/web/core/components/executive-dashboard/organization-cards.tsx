import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Building2, Crown, Layers, Search, UserRound, Users, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { Avatar, EModalPosition, EModalWidth, Loader, ModalCore } from "@plane/ui";
import { getFileURL } from "@plane/utils";
// components
import { MemberPictureButton } from "@/components/core/profile-picture-viewer";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import type { TDeadlineMetrics } from "@/services/deadline.service";
import { deadlineService } from "@/services/deadline.service";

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
  // a developer shows their teamspaces ("Backend"), a team lead the teamspaces they lead ("Backend Team Lead")
  const roleOf = (memberId: string) =>
    organization.categories
      .filter((category) => category.member_ids.includes(memberId))
      .flatMap((category) => {
        if (category.key === "developers") return organization.teamspaces?.[memberId] ?? [];
        if (category.key === "team_leads") {
          const led = organization.led_teamspaces?.[memberId] ?? [];
          return led.length > 0 ? led.map((name) => `${name} Team Lead`) : [singular[category.key]];
        }
        return [singular[category.key] ?? category.label];
      });
  // everyone (admins and other roles included), not only the people in a level
  const everyone =
    organization.member_ids ?? Array.from(new Set(organization.categories.flatMap((category) => category.member_ids)));
  const cards = [
    { key: "total", label: "Total employees", count: organization.total_employees, icon: Users, ids: everyone },
    { key: "levels", label: "Organizational levels", count: organization.levels, icon: Layers, ids: null },
    // everyone else is in Total employees: no card of its own for the developers
    ...organization.categories
      .filter((category) => category.key !== "developers")
      .map((category) => ({
        key: category.key,
        label: category.label,
        count: category.count,
        icon: LEVEL_ICON[category.key] ?? UserRound,
        ids: category.member_ids,
      })),
  ];
  return (
    <>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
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

/** Dashboard → Overview: the organisation cards (they load their own numbers; hidden for whoever can't see them). */
export const OrganizationOverview = observer(function OrganizationOverview(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, error } = useSWR(`DEADLINE_METRICS_${workspaceSlug}`, () => deadlineService.metrics(workspaceSlug), {
    shouldRetryOnError: false,
  });
  if (error) return null;
  if (!data) {
    return (
      <Loader>
        <Loader.Item height="96px" />
      </Loader>
    );
  }
  return <OrganizationCards workspaceSlug={workspaceSlug} organization={data.organization} />;
});
