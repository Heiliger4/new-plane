import type { CSSProperties } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Network, UserRound, Users, X } from "lucide-react";
// plane imports
import type { IDashboardTeamspace } from "@plane/types";
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { BRAND, rgb } from "@/components/branding/eaglelion";
import { MemberPictureButton } from "@/components/core/profile-picture-viewer";
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { executiveDashboardService } from "@/services/executive-dashboard.service";
// local imports
import { ErrorBlock, LoadingBlock, errorMessage } from "./common";

// Cards rise into place one after another, and the lines are dashes marching the way work flows: down from the CTO
// to the Project Lead and Project Manager and into each teamspace, and out along the branch from its middle. Nothing
// moves for people who ask for reduced motion (the dashes stay, still).
const DASH_PX = 12;
const KEYFRAMES = `
@keyframes tree-rise { from { opacity: 0; transform: translateY(10px) scale(0.98); } to { opacity: 1; transform: none; } }
@keyframes tree-flow-down { to { background-position: 0 ${DASH_PX}px; } }
@keyframes tree-flow-left { to { background-position: -${DASH_PX}px 0; } }
@keyframes tree-flow-right { to { background-position: ${DASH_PX}px 0; } }
.tree-rise { animation: tree-rise 0.45s cubic-bezier(0.2, 0.7, 0.2, 1) both; }
.tree-flow-down { animation: tree-flow-down 0.7s linear infinite; }
.tree-flow-left { animation: tree-flow-left 0.7s linear infinite; }
.tree-flow-right { animation: tree-flow-right 0.7s linear infinite; }
@media (prefers-reduced-motion: reduce) {
  .tree-rise, .tree-flow-down, .tree-flow-left, .tree-flow-right { animation: none !important; }
}
`;
const rise = (step: number): CSSProperties => ({ animationDelay: `${step * 70}ms` });

/** A colour per teamspace column, in turn (as RGB, so each can be used at any strength). */
const TEAM_COLORS = ["59,130,246", "16,185,129", "245,158,11", "139,92,246", "20,184,166", "236,72,153"];
// the space between columns (Tailwind gap-5); the branch lines reach half of it either side
const GAP_PX = 20;
// phone: from the top of a teamspace's row to the middle of its card's header (pt-4 plus half the header)
const SPINE_TO_HEADER_PX = 44;

/** A dashed line in a colour, running down (vertical) or across (horizontal); the classes above set it moving. */
const dashes = (color: string, across = false): CSSProperties => ({
  backgroundImage: `repeating-linear-gradient(${across ? "90deg" : "180deg"}, ${rgb(color, 0.9)} 0 ${DASH_PX / 2}px, transparent ${DASH_PX / 2}px ${DASH_PX}px)`,
  backgroundSize: across ? `${DASH_PX}px 100%` : `100% ${DASH_PX}px`,
});

/** A face with a coloured ring (a click shows it enlarged); an empty, dashed circle when nobody holds the place. */
function Portrait(props: { memberId: string | null; size: number; color: string; role: string }) {
  const { memberId, size, color, role } = props;
  if (!memberId)
    return (
      <span
        className="grid flex-shrink-0 place-items-center rounded-full border border-dashed text-placeholder"
        style={{ width: size + 6, height: size + 6, borderColor: rgb(color, 0.6) }}
      >
        <UserRound style={{ width: size / 2, height: size / 2 }} />
      </span>
    );
  return (
    <MemberPictureButton memberId={memberId} subtitle={role}>
      <span
        className="block rounded-full p-[2px]"
        style={{ background: `linear-gradient(135deg, ${rgb(color)}, ${rgb(color, 0.35)})` }}
      >
        <span className="block rounded-full bg-surface-1 p-[1px]">
          <ButtonAvatars showTooltip={false} userIds={memberId} size={size} />
        </span>
      </span>
    </MemberPictureButton>
  );
}

/**
 * The CTOs, Project Leads or Project Managers, framed in the brand gold or maroon; an empty slot when nobody holds
 * the role.
 * One person sits beside the role's name; several are listed under it, two to a row from tablets up.
 */
const LeaderCard = observer(function LeaderCard(props: {
  title: string;
  plural: string;
  memberIds: string[];
  color: string;
  step: number;
}) {
  const { title, plural, memberIds, color, step } = props;
  const { getUserDetails } = useMember();
  const filled = memberIds.length > 0;
  const badge = (
    <span
      className="inline-block rounded-full px-2 py-0.5 text-11 font-semibold tracking-wide uppercase"
      style={{ color: rgb(color), background: rgb(color, 0.12) }}
    >
      {memberIds.length > 1 ? plural : title}
    </span>
  );
  return (
    <div
      className={cn(
        "tree-rise relative mx-auto",
        memberIds.length > 1 ? "w-fit max-w-[min(100%,42rem)] min-w-[16rem]" : "w-full max-w-[21rem]"
      )}
      style={rise(step)}
    >
      <div
        className="rounded-2xl p-px"
        style={{
          background: filled
            ? `linear-gradient(135deg, ${rgb(color)}, ${rgb(color, 0.15)} 60%, ${rgb(color, 0.5)})`
            : rgb(color, 0.25),
          boxShadow: filled ? `0 12px 32px -12px ${rgb(color, 0.45)}` : undefined,
        }}
      >
        {memberIds.length > 1 ? (
          // several people share the role: a row of faces under one title, each name beneath its face
          <div className="rounded-[15px] bg-surface-1 px-4 pt-3 pb-4 sm:px-6">
            <div className="flex items-center justify-center gap-1.5">
              {badge}
              <span
                className="grid size-5 place-items-center rounded-full text-11 font-semibold text-white"
                style={{ background: rgb(color) }}
              >
                {memberIds.length}
              </span>
            </div>
            <ul className="mt-3 flex flex-wrap justify-center gap-x-5 gap-y-4">
              {memberIds.map((memberId) => (
                <li key={memberId} className="flex w-24 flex-col items-center gap-2 text-center">
                  <Portrait memberId={memberId} size={48} color={color} role={title} />
                  <span className="w-full truncate text-13 font-semibold text-primary">
                    {getUserDetails(memberId)?.display_name ?? "Someone"}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="flex items-center gap-4 rounded-[15px] bg-surface-1 px-4 py-3.5 sm:px-5 sm:py-4">
            <Portrait memberId={memberIds[0] ?? null} size={44} color={color} role={title} />
            <div className="min-w-0 flex-1">
              <p className={cn("truncate text-16 font-semibold", filled ? "text-primary" : "text-tertiary")}>
                {filled ? (getUserDetails(memberIds[0])?.display_name ?? "Someone") : "Not assigned yet"}
              </p>
              <div className="mt-1">{badge}</div>
              {!filled && <p className="mt-1 text-11 text-placeholder">Set in project settings, Members</p>}
            </div>
          </div>
        )}
      </div>
    </div>
  );
});

/** A line down between two levels of the tree, in the colour of where it leads, with work flowing down it. */
function Stem(props: { color: string; height?: number; className?: string }) {
  const { color, height = 28, className } = props;
  return (
    <span
      aria-hidden
      className={cn("tree-flow-down mx-auto block w-0.5", className)}
      style={{ ...dashes(color), height }}
    />
  );
}

/**
 * One teamspace: its name and size, its leads (or an empty slot) and the rest of its people. Side by side (tablet up),
 * a branch joins it to its neighbours; on a phone the teamspaces stack, each hanging off one spine on the left, so
 * they read as siblings under the Project Manager rather than one under another.
 */
const TeamColumn = observer(function TeamColumn(props: {
  team: IDashboardTeamspace;
  color: string;
  index: number;
  count: number;
  step: number;
}) {
  const { team, color, index, count, step } = props;
  const isFirst = index === 0;
  const isLast = index === count - 1;
  // work spreads out from the middle of the branch: each half of this column's piece flows away from it
  const middle = (count - 1) / 2;
  const leftward = (half: number) => index + half < middle;
  const { getUserDetails } = useMember();
  const leadIds = team.lead_ids;
  const others = team.members.filter((member) => !leadIds.includes(member.member_id));
  const people = others.length + leadIds.length;
  return (
    <div className="relative pt-4 pl-8 md:pt-7 md:pl-0">
      {/* phone: the spine down the left past this card (to its header, for the last), and an elbow into it */}
      <span
        aria-hidden
        className="tree-flow-down absolute top-0 left-3 w-0.5 md:hidden"
        style={{ ...dashes(BRAND.maroon), height: isLast ? SPINE_TO_HEADER_PX : "100%" }}
      />
      <span
        aria-hidden
        className="tree-flow-right absolute left-3 h-0.5 w-5 md:hidden"
        style={{ ...dashes(color, true), top: SPINE_TO_HEADER_PX }}
      />
      {/* the branch across to the neighbours (half the gap either side), in two halves; side by side only */}
      {!isFirst && (
        <span
          aria-hidden
          className={cn("absolute top-0 hidden h-0.5 md:block", leftward(-0.25) ? "tree-flow-left" : "tree-flow-right")}
          style={{ ...dashes(BRAND.maroon, true), left: -GAP_PX / 2, right: "50%" }}
        />
      )}
      {!isLast && (
        <span
          aria-hidden
          className={cn("absolute top-0 hidden h-0.5 md:block", leftward(0.25) ? "tree-flow-left" : "tree-flow-right")}
          style={{ ...dashes(BRAND.maroon, true), left: "50%", right: -GAP_PX / 2 }}
        />
      )}
      {/* the line down into this card (from the branch, or from the card above when stacked) */}
      <span
        aria-hidden
        className="tree-flow-down absolute top-0 left-1/2 hidden h-7 w-0.5 -translate-x-1/2 md:block"
        style={dashes(color)}
      />
      <div
        className="tree-rise flex h-full flex-col overflow-hidden rounded-2xl border bg-surface-1 transition-transform duration-200 hover:-translate-y-0.5"
        style={{ ...rise(step), borderColor: rgb(color, 0.35), boxShadow: `0 10px 28px -16px ${rgb(color, 0.6)}` }}
      >
        <div
          className="flex items-center gap-2.5 px-4 py-3"
          style={{ background: `linear-gradient(135deg, ${rgb(color, 0.2)}, ${rgb(color, 0.04)})` }}
        >
          <span
            className="grid size-8 flex-shrink-0 place-items-center rounded-lg text-white"
            style={{ background: rgb(color) }}
          >
            <Users className="size-4" />
          </span>
          <span className="min-w-0 flex-1 truncate text-14 font-semibold text-primary">{team.name}</span>
          <span
            className="flex-shrink-0 rounded-full px-2 py-0.5 text-11 font-medium"
            style={{ color: rgb(color), background: rgb(color, 0.12) }}
          >
            {people} {people === 1 ? "person" : "people"}
          </span>
        </div>

        {/* the leads (or one empty slot), each in a box with the teamspace's colour down its side */}
        <div className="px-3 pt-3">
          <div
            className="relative rounded-xl border bg-surface-2 py-2.5 pr-3 pl-3"
            style={{
              borderColor: rgb(color, leadIds.length > 0 ? 0.4 : 0.2),
              borderStyle: leadIds.length > 0 ? "solid" : "dashed",
            }}
          >
            <span
              aria-hidden
              className="absolute inset-y-2 left-0 w-1 rounded-r-full"
              style={{ background: rgb(color) }}
            />
            {leadIds.length > 1 ? (
              // several leads: one box, the title once, a row per lead
              <>
                <p className="mb-2 flex items-center gap-1.5 text-11 font-semibold" style={{ color: rgb(color) }}>
                  Team Leads
                  <span className="rounded-full px-1.5 text-10" style={{ background: rgb(color, 0.15) }}>
                    {leadIds.length}
                  </span>
                </p>
                <ul className="space-y-2">
                  {leadIds.map((leadId) => (
                    <li key={leadId} className="flex items-center gap-2.5">
                      <Portrait memberId={leadId} size={28} color={color} role={`${team.name} Team Lead`} />
                      <span className="min-w-0 truncate text-13 font-semibold text-primary">
                        {getUserDetails(leadId)?.display_name ?? "Someone"}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <div className="flex items-center gap-3">
                <Portrait memberId={leadIds[0] ?? null} size={32} color={color} role={`${team.name} Team Lead`} />
                <span className="min-w-0">
                  <span
                    className={cn(
                      "block truncate text-13 font-semibold",
                      leadIds.length > 0 ? "text-primary" : "text-tertiary"
                    )}
                  >
                    {leadIds.length > 0 ? (getUserDetails(leadIds[0])?.display_name ?? "Someone") : "No lead yet"}
                  </span>
                  <span className="block text-11 font-medium" style={{ color: rgb(color) }}>
                    Team Lead
                  </span>
                </span>
              </div>
            )}
          </div>
        </div>

        <ul className="flex-1 space-y-0.5 p-3">
          {others.length === 0 ? (
            <li className="rounded-lg px-2 py-1.5 text-12 text-placeholder italic">No members yet</li>
          ) : (
            others.map((member) => (
              <li
                key={member.member_id}
                className="flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-13 text-secondary transition-colors hover:bg-layer-1"
              >
                <MemberPictureButton memberId={member.member_id} subtitle={member.role || team.name}>
                  <ButtonAvatars showTooltip={false} userIds={member.member_id} size={22} />
                </MemberPictureButton>
                <span className="min-w-0 flex-1 truncate">
                  {getUserDetails(member.member_id)?.display_name ?? "Member"}
                </span>
                {member.role && <span className="max-w-24 truncate text-11 text-placeholder">{member.role}</span>}
              </li>
            ))
          )}
        </ul>
      </div>
    </div>
  );
});

/**
 * The project's team as a tree: the CTOs, under them the Project Leads and the Project Managers side by side (one
 * level), and under those each of the project's teamspaces with its leads and people. Every role can hold several
 * people; the CTO, Project Lead and Project Manager places are always shown (empty when not set).
 * From tablets up the teamspaces branch out side by side; on a phone they stack, branching off a spine on the left.
 */
export function TeamStructureModal(props: {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  projectName: string;
  ctoIds: string[];
  projectLeadIds: string[];
  projectManagerIds: string[];
}) {
  const { isOpen, onClose, workspaceSlug, projectId, projectName, ctoIds, projectLeadIds, projectManagerIds } = props;
  // the same list the Teamspaces section loads
  const { data, error, mutate } = useSWR(isOpen ? `DASHBOARD_TEAMSPACES_${workspaceSlug}` : null, () =>
    executiveDashboardService.getTeamspaces(workspaceSlug)
  );
  const teams = (data?.teamspaces ?? []).filter((team) => team.project_id === projectId);
  // everyone in the tree, once each
  const peopleCount = new Set([
    ...ctoIds,
    ...projectLeadIds,
    ...projectManagerIds,
    ...teams.flatMap((team) => [...team.lead_ids, ...team.members.map((member) => member.member_id)]),
  ]).size;

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.CENTER} width={EModalWidth.VIIXL}>
      <style>{KEYFRAMES}</style>
      <div className="flex max-h-[88vh] flex-col overflow-hidden">
        {/* header: what this is and how big the team is; closing always top right */}
        <div
          className="relative flex items-start gap-3 border-b border-subtle py-4 pr-14 pl-4 sm:pl-6"
          style={{
            background: `linear-gradient(90deg, ${rgb(BRAND.maroon, 0.1)}, ${rgb(BRAND.gold, 0.06)} 60%, transparent)`,
          }}
        >
          <span
            className="grid size-10 flex-shrink-0 place-items-center rounded-xl text-white shadow-raised-100"
            style={{ background: `linear-gradient(135deg, ${rgb(BRAND.maroon)}, ${rgb(BRAND.gold)})` }}
          >
            <Network className="size-5" />
          </span>
          <div className="min-w-0 flex-1">
            <h3 className="text-18 font-semibold text-primary">Team structure</h3>
            <p className="truncate text-12 text-tertiary">{projectName}</p>
            {data && (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-12">
                <span className="rounded-full border border-subtle bg-surface-1 px-2.5 py-0.5 text-secondary">
                  <span className="font-semibold text-primary">{teams.length}</span>{" "}
                  {teams.length === 1 ? "teamspace" : "teamspaces"}
                </span>
                <span className="rounded-full border border-subtle bg-surface-1 px-2.5 py-0.5 text-secondary">
                  <span className="font-semibold text-primary">{peopleCount}</span>{" "}
                  {peopleCount === 1 ? "person" : "people"}
                </span>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="absolute top-3.5 right-3.5 grid size-8 place-items-center rounded-lg text-tertiary hover:bg-layer-1 hover:text-primary"
          >
            <X className="size-4" />
          </button>
        </div>

        {/* the tree, on a dotted canvas */}
        <div
          className="overflow-auto px-4 pt-7 pb-8 sm:px-6 sm:pt-8 sm:pb-10"
          style={{
            backgroundImage: "radial-gradient(circle, rgba(128,128,128,0.22) 1px, transparent 1.2px)",
            backgroundSize: "20px 20px",
          }}
        >
          {/* as wide as the tree (or the view, if wider): the leaders sit centred over the teamspaces */}
          <div className="mx-auto w-full md:w-max md:min-w-full">
            <LeaderCard title="CTO" plural="CTOs" memberIds={ctoIds} color={BRAND.gold} step={0} />
            <Stem color={BRAND.gold} />
            {/* the Project Lead and the Project Manager, one level: the CTO's line splits to both and they join again
                below, on to the teamspaces (stacked on a phone) */}
            <div className="relative mx-auto grid max-w-[44rem] grid-cols-1 gap-y-4 sm:grid-cols-2 sm:gap-x-5 sm:gap-y-0">
              <span
                aria-hidden
                className="tree-flow-right absolute top-0 right-1/4 left-1/4 hidden h-0.5 sm:block"
                style={dashes(BRAND.gold, true)}
              />
              <span
                aria-hidden
                className="tree-flow-right absolute right-1/4 bottom-0 left-1/4 hidden h-0.5 sm:block"
                style={dashes(BRAND.maroon, true)}
              />
              {(
                [
                  { title: "Project Lead", plural: "Project Leads", ids: projectLeadIds, step: 2 },
                  { title: "Project Manager", plural: "Project Managers", ids: projectManagerIds, step: 3 },
                ] as const
              ).map((role) => (
                <div key={role.title} className="flex flex-col">
                  <Stem color={BRAND.gold} height={20} className="hidden sm:block" />
                  <LeaderCard
                    title={role.title}
                    plural={role.plural}
                    memberIds={[...role.ids]}
                    color={BRAND.maroon}
                    step={role.step}
                  />
                  <Stem color={BRAND.maroon} height={20} className="hidden sm:block" />
                </div>
              ))}
            </div>
            {error ? (
              <div className="mt-8">
                <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />
              </div>
            ) : !data ? (
              <div className="mt-8">
                <LoadingBlock />
              </div>
            ) : teams.length === 0 ? (
              <>
                <Stem color={BRAND.maroon} />
                <p className="tree-rise mx-auto max-w-xs rounded-2xl border border-dashed border-subtle bg-surface-1 px-4 py-4 text-center text-13 text-tertiary">
                  No teamspaces in this project yet
                </p>
              </>
            ) : (
              <>
                {/* side by side the branch leaves from here; stacked, each card's own line takes over */}
                <Stem color={BRAND.maroon} height={24} />
                <div
                  className="relative mx-auto grid max-w-md grid-cols-1 md:max-w-none md:[grid-template-columns:repeat(var(--team-columns),minmax(14rem,1fr))] md:gap-x-5"
                  style={{ "--team-columns": teams.length } as CSSProperties}
                >
                  {/* phone: from under the Project Manager across to the spine the teamspaces hang off */}
                  <span
                    aria-hidden
                    className="tree-flow-left absolute top-0 right-1/2 left-3 h-0.5 md:hidden"
                    style={dashes(BRAND.maroon, true)}
                  />
                  {teams.map((team, index) => (
                    <TeamColumn
                      key={team.id}
                      team={team}
                      color={TEAM_COLORS[index % TEAM_COLORS.length]}
                      index={index}
                      count={teams.length}
                      step={4 + index}
                    />
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </ModalCore>
  );
}
