import { useEffect, useMemo, useState } from "react";
import { sortBy } from "lodash-es";
import useSWR from "swr";
import {
  Archive,
  CalendarDays,
  ChevronDown,
  CircleDot,
  Crown,
  FileText,
  FolderKanban,
  KeyRound,
  Layers,
  Link2,
  LogIn,
  LogOut,
  Megaphone,
  MessageSquare,
  Paperclip,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  Send,
  Settings2,
  ShieldAlert,
  ShieldCheck,
  SmilePlus,
  Tag,
  Trash2,
  UserPlus,
  Users,
  Webhook,
  Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { CycleIcon, ModuleIcon, ViewsIcon, WorkItemsIcon } from "@plane/propel/icons";
import { Avatar, CustomSearchSelect, Loader } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// components
import { BRAND, rgb } from "@/components/branding/eaglelion";
// services
import type {
  TActivityAction,
  TActivityChange,
  TActivityDay,
  TActivityEntry,
  TActivityFilters,
  TActivityMember,
  TActivityMonth,
  TActivityPerson,
} from "@/services/activity-log.service";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { activityLogService } from "@/services/activity-log.service";
// local imports
import { ActivityLogExportMenu } from "./export-menu";

type TIcon = LucideIcon | React.FC<{ className?: string }>;

/** How each kind of thing is named and drawn. */
const TYPES: Record<string, { label: string; icon: TIcon }> = {
  issue: { label: "work item", icon: WorkItemsIcon },
  "sub-work item": { label: "sub-work item", icon: WorkItemsIcon },
  project: { label: "project", icon: FolderKanban },
  cycle: { label: "cycle", icon: CycleIcon },
  "cycle work item": { label: "work items in a cycle", icon: CycleIcon },
  module: { label: "module", icon: ModuleIcon },
  "module work item": { label: "work items in a module", icon: ModuleIcon },
  page: { label: "page", icon: FileText },
  view: { label: "view", icon: ViewsIcon },
  label: { label: "label", icon: Tag },
  state: { label: "state", icon: CircleDot },
  comment: { label: "comment", icon: MessageSquare },
  reaction: { label: "reaction", icon: SmilePlus },
  member: { label: "member", icon: UserPlus },
  invitation: { label: "invitation", icon: UserPlus },
  teamspace: { label: "teamspace", icon: Users },
  link: { label: "link", icon: Link2 },
  attachment: { label: "attachment", icon: Paperclip },
  file: { label: "file", icon: Paperclip },
  webhook: { label: "webhook", icon: Webhook },
  role: { label: "role", icon: KeyRound },
  workspace: { label: "workspace settings", icon: Settings2 },
  account: { label: "sign-in & account event", icon: LogIn },
  "security policy": { label: "security policy", icon: ShieldCheck },
  announcement: { label: "announcement", icon: Megaphone },
};

/** Always offered in the "kind of change" filter, whatever the last six months held. */
const COMMON_KINDS = [
  "issue",
  "project",
  "cycle",
  "module",
  "page",
  "view",
  "comment",
  "label",
  "state",
  "member",
  "account",
];

/** Account events: sign-ins, sign-outs, two-factor and passwords. */
const ACCOUNT_EVENTS: Record<string, { sentence: string; badge: string; icon: LucideIcon; colour: string }> = {
  "sign-in": { sentence: "signed in", badge: "Signed in", icon: LogIn, colour: "99,132,214" },
  "sign-in-failed": { sentence: "failed to sign in", badge: "Failed sign-in", icon: ShieldAlert, colour: "220,68,68" },
  "sign-out": { sentence: "signed out", badge: "Signed out", icon: LogOut, colour: "140,140,150" },
  "two-factor-confirmed": {
    sentence: "confirmed a sign-in with two-factor",
    badge: "Two-factor",
    icon: ShieldCheck,
    colour: "34,160,107",
  },
  "two-factor-failed": {
    sentence: "entered a wrong two-factor code",
    badge: "Wrong code",
    icon: ShieldAlert,
    colour: "220,68,68",
  },
  "two-factor-setup": {
    sentence: "set up two-factor authentication",
    badge: "Two-factor on",
    icon: ShieldCheck,
    colour: "34,160,107",
  },
  "recovery-code-used": {
    sentence: "signed in with a recovery code",
    badge: "Recovery code",
    icon: KeyRound,
    colour: BRAND.gold,
  },
  "two-factor-reset": {
    sentence: "had their two-factor authentication reset",
    badge: "Two-factor reset",
    icon: ShieldAlert,
    colour: BRAND.gold,
  },
  "password-changed": { sentence: "changed their password", badge: "Password", icon: KeyRound, colour: BRAND.gold },
  "password-reset": { sentence: "reset their password", badge: "Password", icon: KeyRound, colour: BRAND.gold },
  "password-reset-requested": {
    sentence: "asked for a password reset code",
    badge: "Password",
    icon: KeyRound,
    colour: BRAND.gold,
  },
  "god-mode-sign-in": { sentence: "signed in to Super Admin", badge: "Super Admin", icon: Crown, colour: "220,68,68" },
  "god-mode-sign-out": {
    sentence: "signed out of Super Admin",
    badge: "Super Admin",
    icon: Crown,
    colour: "140,140,150",
  },
  "god-mode-expired": {
    sentence: "had their Super Admin session end",
    badge: "Super Admin ended",
    icon: Crown,
    colour: "140,140,150",
  },
  "two-factor-required": {
    sentence: "was required to sign in with two-factor",
    badge: "2FA required",
    icon: ShieldCheck,
    colour: "34,160,94",
  },
  "two-factor-not-required": {
    sentence: "no longer has to sign in with two-factor",
    badge: "2FA not required",
    icon: ShieldCheck,
    colour: "140,140,150",
  },
  "response-key-created": {
    sentence: "created a key for encrypted API responses",
    badge: "Encryption key",
    icon: KeyRound,
    colour: BRAND.gold,
  },
  "response-key-revoked": {
    sentence: "revoked a key for encrypted API responses",
    badge: "Encryption key",
    icon: KeyRound,
    colour: "140,140,150",
  },
  "telegram-connected": {
    sentence: "connected Telegram for their mentions",
    badge: "Telegram",
    icon: Send,
    colour: "34,158,217",
  },
  "telegram-disconnected": {
    sentence: "had Telegram disconnected",
    badge: "Telegram",
    icon: Send,
    colour: "140,140,150",
  },
  "god-mode-change": {
    sentence: "changed instance settings in Super Admin",
    badge: "Super Admin",
    icon: Crown,
    colour: "220,68,68",
  },
};

const timeAgo = (iso: string | null) => {
  if (!iso) return "never";
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days} day${days === 1 ? "" : "s"} ago`;
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
};
/** A calendar date, e.g. "16 Apr 2026" (for dates that aren't "how long ago") */
const formatDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "unknown";
const monthLabel = (month: string) =>
  new Date(`${month}-15T12:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" });
const typeOf = (type: string) => TYPES[type] ?? { label: type, icon: Layers };

const ACTION_STYLE: Record<TActivityAction, { label: string; verb: string; colour: string; icon: LucideIcon }> = {
  create: { label: "Created", verb: "created", colour: "34,160,107", icon: Plus },
  update: { label: "Updated", verb: "updated", colour: BRAND.gold, icon: Pencil },
  delete: { label: "Deleted", verb: "deleted", colour: "220,68,68", icon: Trash2 },
  action: { label: "Other", verb: "", colour: "99,132,214", icon: Zap },
};

const VERBS: Record<string, string> = {
  archive: "archived",
  unarchive: "restored",
  restore: "restored",
  join: "joined",
  leave: "left",
  transfer: "transferred",
  duplicate: "duplicated",
  lock: "locked",
  unlock: "unlocked",
  access: "changed access to",
  subscribe: "subscribed to",
  unsubscribe: "unsubscribed from",
  complete: "completed",
  accept: "accepted",
  decline: "declined",
  resend: "resent",
  reset: "reset",
  ask: "asked",
  reactivate: "reactivated",
  "delete-permanently": "permanently deleted",
  "reset-password": "reset the password of",
};
const verbOf = (entry: TActivityEntry) =>
  entry.action === "action"
    ? (VERBS[entry.verb] ?? entry.verb.replace(/-/g, " "))
    : entry.action === "create" &&
        (entry.resource_type === "cycle work item" || entry.resource_type === "module work item")
      ? "added"
      : ACTION_STYLE[entry.action].verb;

const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();

const dayLabel = (iso: string) => {
  const day = new Date(`${iso}T12:00:00`);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  const long = day.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" });
  if (sameDay(day, today)) return { title: "Today", subtitle: long };
  if (sameDay(day, yesterday)) return { title: "Yesterday", subtitle: long };
  return {
    title: day.toLocaleDateString(undefined, { weekday: "long" }),
    subtitle: day.toLocaleDateString(undefined, { month: "long", day: "numeric", year: "numeric" }),
  };
};

const deviceOf = (userAgent: string) => {
  const ua = userAgent.toLowerCase();
  const browser = ua.includes("edg/")
    ? "Edge"
    : ua.includes("chrome")
      ? "Chrome"
      : ua.includes("firefox")
        ? "Firefox"
        : ua.includes("safari")
          ? "Safari"
          : ua
            ? "A browser"
            : "";
  const os = ua.includes("android")
    ? "Android"
    : ua.includes("iphone") || ua.includes("ipad")
      ? "iOS"
      : ua.includes("mac os")
        ? "macOS"
        : ua.includes("windows")
          ? "Windows"
          : ua.includes("linux")
            ? "Linux"
            : "";
  return [browser, os].filter(Boolean).join(" on ");
};

const capitalise = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

function ChangeValue(props: { change: Pick<TActivityChange, "kind" | "value"> }) {
  const { change } = props;
  switch (change.kind) {
    case "changed":
      return <span className="text-tertiary italic">changed</span>;
    case "people":
      return change.value.length ? (
        <span className="flex flex-wrap items-center gap-1">
          {change.value.map((person: { name: string; avatar: string }) => (
            <span
              key={`${person.name}-${person.avatar}`}
              className="flex items-center gap-1 rounded-full bg-layer-2 py-0.5 pr-2 pl-0.5"
            >
              <Avatar name={person.name} src={getFileURL(person.avatar ?? "")} size="sm" />
              {person.name}
            </span>
          ))}
        </span>
      ) : (
        <span className="text-tertiary">nobody</span>
      );
    case "states":
    case "labels":
      return change.value.length ? (
        <span className="flex flex-wrap items-center gap-1">
          {change.value.map((item: { name: string; color: string }) => (
            <span
              key={`${item.name}-${item.color}`}
              className="flex items-center gap-1.5 rounded-full border border-subtle px-2 py-0.5"
            >
              <span className="h-2 w-2 rounded-full" style={{ background: item.color || "currentColor" }} />
              {item.name}
            </span>
          ))}
        </span>
      ) : (
        <span className="text-tertiary">none</span>
      );
    case "list":
      return change.value.length ? (
        <span>{(change.value as string[]).join(", ")}</span>
      ) : (
        <span className="text-tertiary">none</span>
      );
    case "boolean":
      return <span>{change.value ? "Yes" : "No"}</span>;
    case "object":
      return <span className="font-code text-11">{JSON.stringify(change.value).slice(0, 120)}</span>;
    default:
      return change.value === null || change.value === "" ? (
        <span className="text-tertiary">empty</span>
      ) : (
        <span className="break-all">{String(change.value)}</span>
      );
  }
}

const isEmpty = (value: unknown) =>
  value === null || value === undefined || value === "" || (Array.isArray(value) && value.length === 0);

// "2026-12-10" (or a full date-time) reads as "Dec 10, 2026"
const DATE_VALUE = /^\d{4}-\d{2}-\d{2}(T[\d:.]+(Z|[+-]\d{2}:?\d{2})?)?$/;
const readable = (change: Pick<TActivityChange, "kind" | "value">) =>
  change.kind === "text" && typeof change.value === "string" && DATE_VALUE.test(change.value)
    ? {
        ...change,
        value: new Date(change.value.length === 10 ? `${change.value}T00:00:00` : change.value).toLocaleDateString(
          undefined,
          { month: "short", day: "numeric", year: "numeric" }
        ),
      }
    : change;

/**
 * One change as a sentence: "Due date updated from Dec 10, 2026 to Dec 12, 2026", "Assignees set to Abel",
 * "Due date removed (was Dec 10, 2026)", "Priority stayed High".
 */
function ChangeSentence(props: { change: TActivityChange; action: TActivityEntry["action"] }) {
  const { change, action } = props;
  const label = <span className="font-medium text-primary">{change.label}</span>;
  const after = <ChangeValue change={readable(change)} />;
  const before = <ChangeValue change={readable({ kind: change.kind, value: change.before })} />;
  if (change.kind === "changed")
    return (
      <>
        {label} <span>updated</span>
      </>
    );
  if (change.unchanged)
    return (
      <>
        {label} <span>stayed</span> {after}
      </>
    );
  if (change.has_before && !isEmpty(change.before) && isEmpty(change.value))
    return (
      <>
        {label} <span>removed (was</span> {before}
        <span>)</span>
      </>
    );
  if (change.has_before && !isEmpty(change.before))
    return (
      <>
        {label} <span>updated from</span>
        <span className="text-tertiary">{before}</span>
        <span>to</span> {after}
      </>
    );
  return (
    <>
      {label} <span>{action === "create" ? "is" : "set to"}</span> {after}
    </>
  );
}

function Entry(props: { entry: TActivityEntry; isLast: boolean; sameMoment?: boolean }) {
  const { entry, isLast, sameMoment } = props;
  const [showDetails, setShowDetails] = useState(false);
  const type = typeOf(entry.resource_type);
  const style = ACTION_STYLE[entry.action];
  const TypeIcon = type.icon;
  // on something just created, its name already says what it is and big fields would only say "changed"
  const changes = entry.changes.filter(
    (change) => entry.action !== "create" || (!["name", "title"].includes(change.field) && change.kind !== "changed")
  );
  const name =
    entry.actor?.display_name ||
    [entry.actor?.first_name, entry.actor?.last_name].filter(Boolean).join(" ") ||
    "Someone";

  return (
    <li className="relative flex gap-3 pb-5">
      {/* the timeline */}
      {!isLast && (
        <span aria-hidden className="absolute top-9 bottom-0 left-[3.95rem] w-px bg-[var(--border-subtle)]" />
      )}
      <EntryTime entry={entry} sameMoment={sameMoment} />
      <span
        className="relative z-10 grid h-8 w-8 flex-shrink-0 place-items-center rounded-full border"
        style={{ background: rgb(style.colour, 0.12), borderColor: rgb(style.colour, 0.45), color: rgb(style.colour) }}
        title={style.label}
      >
        <TypeIcon className="h-3.5 w-3.5" />
      </span>
      <div className="min-w-0 flex-1 rounded-xl border border-subtle bg-surface-1 px-4 py-3 transition-colors hover:border-strong">
        <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-13 text-secondary">
          <Avatar name={name} src={getFileURL(entry.actor?.avatar ?? "")} size="sm" />
          <span className="font-semibold text-primary">{name}</span>
          <span>{verbOf(entry)}</span>
          <span>
            {entry.action === "action" || entry.resource_type === "workspace"
              ? entry.resource_type === "workspace"
                ? ""
                : `the ${type.label}`
              : entry.action === "create"
                ? `a ${type.label}`
                : `the ${type.label}`}
          </span>
          {entry.resource_type === "workspace" && <span className="font-medium text-primary">workspace settings</span>}
          {entry.resource_name && entry.resource_type !== "workspace" && (
            <span className="max-w-full truncate font-medium text-primary" title={entry.resource_name}>
              {entry.resource_name}
            </span>
          )}
          {entry.parent_name && (
            <>
              <span>on</span>
              <span className="max-w-full truncate font-medium text-primary" title={entry.parent_name}>
                {entry.parent_name}
              </span>
            </>
          )}
          <span
            className="ml-auto flex-shrink-0 rounded-sm px-1.5 py-0.5 text-10 font-semibold tracking-wide uppercase"
            style={{ background: rgb(style.colour, 0.12), color: rgb(style.colour) }}
          >
            {entry.action === "action" ? (VERBS[entry.verb] ?? entry.verb) : style.label}
          </span>
        </div>

        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-11 text-tertiary">
          {entry.project_name && (
            <span className="flex items-center gap-1 rounded-sm bg-layer-1 px-1.5 py-0.5">
              <FolderKanban className="h-3 w-3" /> {entry.project_name}
            </span>
          )}
          {entry.via_api_token && (
            <span className="flex items-center gap-1 rounded-sm bg-layer-1 px-1.5 py-0.5">
              <KeyRound className="h-3 w-3" /> via API
            </span>
          )}
          {entry.action === "delete" && (
            <span className="flex items-center gap-1 rounded-sm bg-layer-1 px-1.5 py-0.5">
              <Archive className="h-3 w-3" /> no longer in the workspace
            </span>
          )}
        </div>

        {changes.length > 0 && (
          <ul className="mt-3 flex flex-col gap-2 border-t border-subtle pt-3 text-12 text-secondary">
            {changes.map((change) => (
              <li
                key={change.field}
                className={cn("flex flex-wrap items-center gap-1.5", change.unchanged && "opacity-60")}
              >
                <ChangeSentence change={change} action={entry.action} />
              </li>
            ))}
          </ul>
        )}

        <button
          type="button"
          onClick={() => setShowDetails((value) => !value)}
          className="mt-2 text-11 text-tertiary hover:text-secondary"
        >
          {showDetails ? "Hide details" : "Details"}
        </button>
        {showDetails && (
          <div className="mt-2 grid gap-1 rounded-lg bg-layer-1 p-3 text-11 text-secondary">
            <span>
              <span className="text-tertiary">When: </span>
              {new Date(entry.created_at).toLocaleString()}
            </span>
            {entry.actor?.email && (
              <span>
                <span className="text-tertiary">Account: </span>
                {entry.actor.email}
              </span>
            )}
            {entry.ip_address && (
              <span>
                <span className="text-tertiary">From: </span>
                {entry.ip_address}
                {entry.user_agent ? ` · ${deviceOf(entry.user_agent)}` : ""}
              </span>
            )}
            <span className="font-code break-all">
              <span className="font-sans text-tertiary">Request: </span>
              {entry.method} {entry.path}
            </span>
          </div>
        )}
      </div>
    </li>
  );
}

const REASONS: Record<string, string> = {
  AUTHENTICATION_FAILED_SIGN_IN: "wrong password",
  INVALID_MAGIC_CODE_SIGN_IN: "wrong code",
  EXPIRED_MAGIC_CODE_SIGN_IN: "expired code",
  EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN: "too many attempts",
  USER_ACCOUNT_DEACTIVATED: "account deactivated",
  RATE_LIMIT_EXCEEDED: "too many attempts",
};

/** A sign-in, sign-out, two-factor or password event. */
function AccountEntry(props: { entry: TActivityEntry; isLast: boolean; sameMoment?: boolean }) {
  const { entry, isLast, sameMoment } = props;
  const event = ACCOUNT_EVENTS[entry.verb] ?? {
    sentence: entry.verb.replace(/-/g, " "),
    badge: "Account",
    icon: LogIn,
    colour: "99,132,214",
  };
  const EventIcon = event.icon;
  const name =
    entry.actor?.display_name ||
    [entry.actor?.first_name, entry.actor?.last_name].filter(Boolean).join(" ") ||
    entry.resource_name ||
    "Someone";
  const detail = (field: string) => entry.changes.find((change) => change.field === field)?.value as string | undefined;
  const method = detail("method");
  const reason = detail("reason");
  const resetBy = detail("reset_by");
  const device = deviceOf(entry.user_agent);
  const chips = [
    method ? `with ${method === "email" ? "password" : method}` : "",
    reason ? (REASONS[reason] ?? reason.toLowerCase().replace(/_/g, " ")) : "",
    resetBy ? `by ${resetBy}` : "",
    device,
    entry.ip_address,
  ].filter(Boolean);
  return (
    <li className="relative flex gap-3 pb-5">
      {!isLast && (
        <span aria-hidden className="absolute top-9 bottom-0 left-[3.95rem] w-px bg-[var(--border-subtle)]" />
      )}
      <EntryTime entry={entry} sameMoment={sameMoment} />
      <span
        className="relative z-10 grid h-8 w-8 flex-shrink-0 place-items-center rounded-full border"
        style={{ background: rgb(event.colour, 0.12), borderColor: rgb(event.colour, 0.45), color: rgb(event.colour) }}
      >
        <EventIcon className="h-3.5 w-3.5" />
      </span>
      <div className="min-w-0 flex-1 rounded-xl border border-dashed border-subtle bg-surface-1 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-13 text-secondary">
          <Avatar name={name} src={getFileURL(entry.actor?.avatar ?? "")} size="sm" />
          <span className="font-semibold text-primary">{name}</span>
          <span>{event.sentence}</span>
          <span
            className="ml-auto flex-shrink-0 rounded-sm px-1.5 py-0.5 text-10 font-semibold tracking-wide uppercase"
            style={{ background: rgb(event.colour, 0.12), color: rgb(event.colour) }}
          >
            {event.badge}
          </span>
        </div>
        {chips.length > 0 && (
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-11 text-tertiary">
            {chips.map((chip) => (
              <span key={chip} className="rounded-sm bg-layer-1 px-1.5 py-0.5">
                {chip}
              </span>
            ))}
          </div>
        )}
      </div>
    </li>
  );
}

/** When each member last signed in and was last active. */
function LastSeen(props: { members: TActivityMember[] }) {
  const { members } = props;
  const [showAll, setShowAll] = useState(false);
  if (!members.length) return null;
  const shown = showAll ? members : members.slice(0, 24);
  return (
    <section className="rounded-2xl border border-subtle bg-layer-1 p-4">
      <div className="mb-3 flex items-center justify-between gap-3">
        <div>
          <h4 className="text-14 font-semibold text-primary">Last seen</h4>
          <p className="text-12 text-tertiary">
            When each member last signed in and was last active, and when their account was created.
          </p>
        </div>
        <span className="text-12 text-tertiary">
          {
            members.filter(
              (member) => member.last_active && Date.now() - new Date(member.last_active).getTime() < 86_400_000
            ).length
          }{" "}
          active today
        </span>
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {shown.map((member) => {
          const name = member.display_name || [member.first_name, member.last_name].filter(Boolean).join(" ");
          const isRecent = member.last_active && Date.now() - new Date(member.last_active).getTime() < 15 * 60_000;
          return (
            <div
              key={member.id}
              className="flex items-start gap-2.5 rounded-xl border border-subtle bg-surface-1 px-3 py-2.5"
            >
              <span className="relative">
                <Avatar name={name} src={getFileURL(member.avatar ?? "")} size="md" />
                {isRecent && (
                  <span className="absolute -right-0.5 -bottom-0.5 h-2.5 w-2.5 rounded-full bg-[rgb(34,160,107)] ring-2 ring-[var(--bg-surface-1)]" />
                )}
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-1.5">
                  <span className="truncate text-13 font-medium text-primary">{name}</span>
                  {member.role && (
                    <span className="flex-shrink-0 rounded-sm bg-layer-2 px-1 text-10 text-tertiary">
                      {member.role}
                    </span>
                  )}
                </span>
                <span className="block text-11 text-secondary">
                  {member.last_login ? "Signed in" : "Never signed in"}
                  {member.last_login ? ` ${timeAgo(member.last_login)}` : ""}
                  {member.last_login && member.last_login_medium
                    ? ` · ${member.last_login_medium === "email" ? "password" : member.last_login_medium}`
                    : ""}
                </span>
                <span className="block truncate text-11 text-tertiary" title={member.last_login_device}>
                  {member.last_active ? `Active ${timeAgo(member.last_active)}` : "No activity yet"}
                  {member.last_login_device ? ` · ${deviceOf(member.last_login_device)}` : ""}
                </span>
                <span className="mt-0.5 flex items-center gap-1 text-11 text-tertiary">
                  <CalendarDays className="h-3 w-3" />
                  Account created {formatDate(member.account_created)}
                </span>
              </span>
            </div>
          );
        })}
      </div>
      {members.length > 24 && (
        <button
          type="button"
          onClick={() => setShowAll((value) => !value)}
          className="mt-3 text-12 text-secondary hover:text-primary"
        >
          {showAll ? "Show fewer" : `Show all ${members.length} members`}
        </button>
      )}
    </section>
  );
}

/** One month of the log: a header with its totals, opening onto that month's days (newest first). */
function MonthGroup(props: {
  month: TActivityMonth;
  days: TActivityDay[];
  isOpen: boolean;
  onToggle: () => void;
  children: (day: TActivityDay) => React.ReactNode;
}) {
  const { month, days, isOpen, onToggle, children } = props;
  const label = monthLabel(month.month);
  if (month.total === 0) {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-dashed border-subtle px-4 py-2.5 sm:px-5">
        <CalendarDays className="h-4 w-4 text-placeholder" />
        <span className="text-13 font-medium text-tertiary">{label}</span>
        <span className="ml-auto text-12 text-placeholder">No activity</span>
      </div>
    );
  }
  return (
    <section aria-label={label}>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={isOpen}
        className="sticky top-0 z-[1] flex w-full items-center gap-3 rounded-xl border border-subtle bg-surface-1 px-4 py-2.5 text-left transition-colors hover:border-strong sm:px-5"
      >
        <CalendarDays className="h-4 w-4 text-[rgb(160,58,67)]" />
        <span className="text-14 font-semibold text-primary">{label}</span>
        <span className="text-12 text-tertiary tabular-nums">
          {month.total} {month.total === 1 ? "change" : "changes"} · {month.active_days}{" "}
          {month.active_days === 1 ? "day" : "days"}
        </span>
        <ChevronDown className={cn("ml-auto h-4 w-4 text-tertiary transition-transform", { "rotate-180": isOpen })} />
      </button>
      {isOpen && <div className="mt-2.5 space-y-2.5 border-l-2 border-subtle pl-3 sm:pl-4">{days.map(children)}</div>}
    </section>
  );
}

/** The time of an entry; changes made at the same second as the one above are marked as simultaneous. */
function EntryTime(props: { entry: TActivityEntry; sameMoment?: boolean }) {
  const { entry, sameMoment } = props;
  return (
    <span className="flex w-11 flex-shrink-0 flex-col items-end pt-1.5 text-right tabular-nums">
      {sameMoment ? (
        <span
          className="rounded-sm bg-layer-2 px-1 text-9 leading-4 font-medium text-secondary"
          title="At the same moment as the entry above"
        >
          same time
        </span>
      ) : (
        <>
          <span className="text-11 leading-4 text-tertiary">{entry.time}</span>
          <span className="text-9 leading-3 text-placeholder">:{entry.seconds}</span>
        </>
      )}
    </span>
  );
}

function DayEntries(props: { workspaceSlug: string; day: string; filters: TActivityFilters }) {
  const { workspaceSlug, day, filters } = props;
  const [pages, setPages] = useState<TActivityEntry[][]>([]);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const key = `ACTIVITY_DAY_${workspaceSlug}_${day}_${JSON.stringify(filters)}`;
  const { data, isLoading } = useSWR(key, () => activityLogService.day(workspaceSlug, day, filters), {
    revalidateOnFocus: false,
  });

  useEffect(() => {
    if (!data) return;
    setPages([data.entries]);
    setNextOffset(data.next_offset);
  }, [data]);

  const loadMore = async () => {
    if (nextOffset === null) return;
    setIsLoadingMore(true);
    try {
      const more = await activityLogService.day(workspaceSlug, day, filters, nextOffset);
      setPages((prev) => [...prev, more.entries]);
      setNextOffset(more.next_offset);
    } finally {
      setIsLoadingMore(false);
    }
  };

  const entries = pages.flat();
  if (isLoading && !entries.length)
    return (
      <Loader className="space-y-3 px-4 py-4">
        <Loader.Item height="64px" />
        <Loader.Item height="64px" />
      </Loader>
    );
  if (!entries.length)
    return <p className="px-4 py-6 text-center text-13 text-tertiary">Nothing matches the filters.</p>;
  return (
    <div className="px-2 pt-4 pb-1 sm:px-4">
      <ol>
        {entries.map((entry, index) =>
          entry.resource_type === "account" ? (
            <AccountEntry
              key={entry.id}
              entry={entry}
              isLast={index === entries.length - 1}
              sameMoment={index > 0 && entries[index - 1].created_at.slice(0, 19) === entry.created_at.slice(0, 19)}
            />
          ) : (
            <Entry
              key={entry.id}
              entry={entry}
              isLast={index === entries.length - 1}
              sameMoment={index > 0 && entries[index - 1].created_at.slice(0, 19) === entry.created_at.slice(0, 19)}
            />
          )
        )}
      </ol>
      {nextOffset !== null && (
        <div className="flex justify-center pb-3">
          <button
            type="button"
            onClick={() => void loadMore()}
            disabled={isLoadingMore}
            className="rounded-full border border-subtle px-4 py-1.5 text-12 text-secondary hover:border-strong hover:text-primary disabled:opacity-50"
          >
            {isLoadingMore ? "Loading…" : `Show more (${(data?.total ?? 0) - entries.length} left)`}
          </button>
        </div>
      )}
    </div>
  );
}

function DayAccordion(props: {
  workspaceSlug: string;
  day: TActivityDay;
  filters: TActivityFilters;
  isOpen: boolean;
  onToggle: () => void;
}) {
  const { workspaceSlug, day, filters, isOpen, onToggle } = props;
  const label = dayLabel(day.date);
  const segments: { action: TActivityAction; count: number }[] = [
    { action: "create", count: day.creates },
    { action: "update", count: day.updates },
    { action: "delete", count: day.deletes },
    { action: "action", count: day.actions },
  ];
  return (
    <section
      className={cn(
        "overflow-hidden rounded-2xl border bg-layer-1 transition-colors",
        isOpen ? "border-strong" : "border-subtle hover:border-strong"
      )}
    >
      <button
        type="button"
        onClick={onToggle}
        className="flex w-full items-center gap-4 px-4 py-3.5 text-left sm:px-5"
        aria-expanded={isOpen}
      >
        <div className="w-36 flex-shrink-0">
          <p className="text-14 font-semibold text-primary">{label.title}</p>
          <p className="text-11 text-tertiary">{label.subtitle}</p>
        </div>
        <div className="hidden min-w-0 flex-1 flex-col gap-1.5 md:flex">
          <div className="flex h-1.5 w-full max-w-sm overflow-hidden rounded-full bg-layer-2">
            {segments
              .filter((segment) => segment.count)
              .map((segment) => (
                <span
                  key={segment.action}
                  style={{
                    width: `${(segment.count / day.total) * 100}%`,
                    background: rgb(ACTION_STYLE[segment.action].colour),
                  }}
                  title={`${ACTION_STYLE[segment.action].label}: ${segment.count}`}
                />
              ))}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {day.top_types.map((item) => (
              <span key={item.type} className="rounded-sm bg-layer-2 px-1.5 py-0.5 text-10 text-secondary">
                {item.count} {typeOf(item.type).label}
                {item.count === 1 ? "" : "s"}
              </span>
            ))}
          </div>
        </div>
        <div className="ml-auto flex flex-shrink-0 items-center gap-3">
          <span
            className="flex -space-x-1.5"
            title={`${day.people_count} ${day.people_count === 1 ? "person" : "people"}`}
          >
            {day.people.slice(0, 5).map((person) => (
              <span key={person.id} className="rounded-full ring-2 ring-[var(--bg-layer-1)]">
                <Avatar name={person.display_name} src={getFileURL(person.avatar ?? "")} size="sm" />
              </span>
            ))}
            {day.people_count > 5 && (
              <span className="grid h-5 w-5 place-items-center rounded-full bg-layer-2 text-9 text-secondary ring-2 ring-[var(--bg-layer-1)]">
                +{day.people_count - 5}
              </span>
            )}
          </span>
          <span className="min-w-[3.5rem] rounded-full bg-layer-2 px-2.5 py-1 text-center text-12 font-semibold text-primary tabular-nums">
            {day.total}
          </span>
          <ChevronDown className={cn("h-4 w-4 text-tertiary transition-transform", isOpen && "rotate-180")} />
        </div>
      </button>
      {isOpen && (
        <div className="border-t border-subtle bg-[var(--bg-surface-1)]/40">
          <DayEntries workspaceSlug={workspaceSlug} day={day.date} filters={filters} />
        </div>
      )}
    </section>
  );
}

/**
 * The workspace activity log: every change in the last six months, one accordion per day (newest first), with filters
 * by kind of change, kind of thing, person and a search.
 */
export function WorkspaceActivityLog(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [action, setAction] = useState<TActivityAction | "">("");
  const [type, setType] = useState("");
  const [actor, setActor] = useState("");
  const [openDays, setOpenDays] = useState<Set<string> | null>(null);

  // search as people type, without a request per key
  useEffect(() => {
    const timer = setTimeout(() => setQuery(search.trim()), 350);
    return () => clearTimeout(timer);
  }, [search]);

  const filters = useMemo<TActivityFilters>(() => ({ q: query, action, type, actor }), [query, action, type, actor]);
  const { data, isLoading } = useSWR(
    `ACTIVITY_DAYS_${workspaceSlug}_${JSON.stringify(filters)}`,
    () => activityLogService.days(workspaceSlug, filters),
    { revalidateOnFocus: false }
  );
  // all people and kinds seen in the last 30 days, for the filters (from the unfiltered summary)
  const { data: everything } = useSWR(
    `ACTIVITY_DAYS_${workspaceSlug}_ALL`,
    () => activityLogService.days(workspaceSlug, {}),
    {
      revalidateOnFocus: false,
    }
  );

  const days = data?.days ?? [];
  const open = openDays ?? new Set(days.slice(0, 1).map((day) => day.date));
  const toggle = (date: string) => {
    const next = new Set(open);
    if (next.has(date)) next.delete(date);
    else next.add(date);
    setOpenDays(next);
  };
  // months of the kept window, newest first (months with nothing recorded are listed too)
  const months: TActivityMonth[] = data?.months ?? [];
  const [openMonthsState, setOpenMonths] = useState<Set<string> | null>(null);
  // the newest month with activity starts open
  const openMonths =
    openMonthsState ??
    new Set(
      months
        .filter((month) => month.total > 0)
        .slice(0, 1)
        .map((month) => month.month)
    );
  const toggleMonth = (month: string) => {
    const next = new Set(openMonths);
    if (next.has(month)) next.delete(month);
    else next.add(month);
    setOpenMonths(next);
  };

  const totals = days.reduce(
    (acc, day) => ({
      total: acc.total + day.total,
      creates: acc.creates + day.creates,
      updates: acc.updates + day.updates,
      deletes: acc.deletes + day.deletes,
    }),
    { total: 0, creates: 0, updates: 0, deletes: 0 }
  );
  // everyone in the workspace, the most active first
  const people = useMemo(() => {
    const map = new Map<string, TActivityPerson>();
    for (const member of everything?.members ?? [])
      map.set(member.id, { id: member.id, display_name: member.display_name, avatar: member.avatar, count: 0 });
    for (const day of everything?.days ?? [])
      for (const person of day.people) {
        const current = map.get(person.id);
        map.set(person.id, { ...person, count: (current?.count ?? 0) + person.count });
      }
    return sortBy([...map.values()], (person) => [-person.count, person.display_name.toLowerCase()]);
  }, [everything]);
  const selectedPerson = people.find((person) => person.id === actor);
  const kinds = useMemo(() => {
    const counts = new Map<string, number>();
    for (const day of everything?.days ?? [])
      for (const item of day.top_types) counts.set(item.type, (counts.get(item.type) ?? 0) + item.count);
    const seen = sortBy([...counts.entries()], ([, count]) => -count).map(([kind]) => kind);
    return [...new Set([...COMMON_KINDS, ...seen])];
  }, [everything]);
  const [tab, setTab] = useState<"activity" | "people">("activity");
  const { getWorkspaceBySlug } = useWorkspace();
  const workspaceName = getWorkspaceBySlug(workspaceSlug)?.name ?? "Workspace";
  // the filters in words, for the export
  const filterSummary = [
    query && `"${query}"`,
    action && ACTION_STYLE[action].label,
    type && typeOf(type).label,
    actor && (people.find((person) => person.id === actor)?.display_name ?? "one person"),
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <div className="space-y-5">
      {/* the last 30 days at a glance */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: "Changes", value: totals.total, colour: BRAND.maroon },
          { label: "Created", value: totals.creates, colour: ACTION_STYLE.create.colour },
          { label: "Updated", value: totals.updates, colour: ACTION_STYLE.update.colour },
          { label: "Deleted", value: totals.deletes, colour: ACTION_STYLE.delete.colour },
        ].map((stat) => (
          <div key={stat.label} className="rounded-xl border border-subtle bg-layer-1 px-4 py-3">
            <p className="text-24 leading-none font-bold text-primary tabular-nums">{stat.value}</p>
            <p className="mt-1.5 flex items-center gap-1.5 text-11 tracking-wide text-tertiary uppercase">
              <span className="h-1.5 w-1.5 rounded-full" style={{ background: rgb(stat.colour) }} />
              {stat.label}
            </p>
          </div>
        ))}
      </div>

      {/* activity, or who signed in when */}
      <div className="flex items-center gap-1 border-b border-subtle">
        {(
          [
            { key: "activity", label: "Activity", count: totals.total },
            { key: "people", label: "Last seen", count: everything?.members?.length ?? 0 },
          ] as const
        ).map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            className={cn(
              "-mb-px flex items-center gap-2 border-b-2 px-3 py-2 text-13 font-medium transition-colors",
              tab === item.key
                ? "border-[rgb(160,58,67)] text-primary"
                : "border-transparent text-tertiary hover:text-secondary"
            )}
          >
            {item.label}
            <span className="rounded-full bg-layer-2 px-1.5 text-11 text-secondary tabular-nums">{item.count}</span>
          </button>
        ))}
        {tab === "activity" && (
          <ActivityLogExportMenu
            workspaceSlug={workspaceSlug}
            workspaceName={workspaceName}
            filters={filters}
            filterSummary={filterSummary}
          />
        )}
      </div>

      {tab === "people" ? (
        <LastSeen members={everything?.members ?? []} />
      ) : (
        <>
          {/* filters */}
          <div className="flex flex-col gap-3 rounded-xl border border-subtle bg-layer-1 p-3 lg:flex-row lg:items-center">
            <label className="flex flex-1 items-center gap-2 rounded-lg border border-subtle bg-surface-1 px-3 py-1.5">
              <Search className="h-3.5 w-3.5 text-placeholder" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search names, projects, people…"
                className="w-full bg-transparent text-13 text-primary outline-none placeholder:text-placeholder"
              />
            </label>
            <div className="flex flex-wrap items-center gap-1">
              {(["", "create", "update", "delete", "action"] as const).map((key) => (
                <button
                  key={key || "all"}
                  type="button"
                  onClick={() => setAction(key)}
                  className={cn(
                    "rounded-full px-3 py-1 text-12 transition-colors",
                    action === key
                      ? "bg-[rgba(160,58,67,0.15)] font-medium text-primary"
                      : "text-secondary hover:bg-layer-2"
                  )}
                >
                  {key ? ACTION_STYLE[key].label : "All"}
                </button>
              ))}
            </div>
            <CustomSearchSelect
              value={type}
              onChange={(value: string) => setType(value)}
              maxHeight="lg"
              placement="bottom-start"
              buttonClassName="h-8 min-w-[11rem] gap-2 rounded-lg border-subtle bg-surface-1 px-2.5 text-12"
              optionsClassName="text-12"
              label={
                <span className="flex items-center gap-1.5 text-secondary" aria-label="Kind of change">
                  {type ? (
                    <>
                      {(() => {
                        const Icon = typeOf(type).icon;
                        return <Icon className="h-3.5 w-3.5" />;
                      })()}
                      <span className="text-primary">{capitalise(typeOf(type).label)}</span>
                    </>
                  ) : (
                    "Everything"
                  )}
                </span>
              }
              options={[
                { value: "", query: "everything all", content: <span>Everything</span> },
                ...kinds.map((kind) => {
                  const Icon = typeOf(kind).icon;
                  return {
                    value: kind,
                    query: typeOf(kind).label,
                    content: (
                      <span className="flex items-center gap-2">
                        <Icon className="h-3.5 w-3.5 text-tertiary" />
                        {capitalise(typeOf(kind).label)}
                      </span>
                    ),
                  };
                }),
              ]}
            />
            <CustomSearchSelect
              value={actor}
              onChange={(value: string) => setActor(value)}
              maxHeight="lg"
              placement="bottom-start"
              buttonClassName="h-8 min-w-[11rem] gap-2 rounded-lg border-subtle bg-surface-1 px-2.5 text-12"
              optionsClassName="text-12"
              label={
                <span className="flex items-center gap-1.5 text-secondary" aria-label="Person">
                  {selectedPerson ? (
                    <>
                      <Avatar
                        name={selectedPerson.display_name}
                        src={getFileURL(selectedPerson.avatar ?? "")}
                        size="sm"
                      />
                      <span className="text-primary">{selectedPerson.display_name}</span>
                    </>
                  ) : (
                    "Everyone"
                  )}
                </span>
              }
              options={[
                { value: "", query: "everyone all", content: <span>Everyone</span> },
                ...people.map((person) => ({
                  value: person.id,
                  query: person.display_name,
                  content: (
                    <span className="flex w-full items-center gap-2">
                      <Avatar name={person.display_name} src={getFileURL(person.avatar ?? "")} size="sm" />
                      <span className="flex-1 truncate">{person.display_name}</span>
                      {person.count ? <span className="text-tertiary">{person.count}</span> : null}
                    </span>
                  ),
                })),
              ]}
            />
            <button
              type="button"
              onClick={() => setType(type === "account" ? "" : "account")}
              className={cn(
                "flex items-center gap-1 rounded-full px-3 py-1 text-12 transition-colors",
                type === "account"
                  ? "bg-[rgba(99,132,214,0.18)] font-medium text-primary"
                  : "text-secondary hover:bg-layer-2"
              )}
            >
              <LogIn className="h-3 w-3" /> Sign-ins
            </button>
            {(search || action || type || actor) && (
              <button
                type="button"
                onClick={() => {
                  setSearch("");
                  setAction("");
                  setType("");
                  setActor("");
                }}
                className="flex items-center gap-1 text-12 text-tertiary hover:text-primary"
              >
                <RotateCcw className="h-3 w-3" /> Clear
              </button>
            )}
          </div>

          {/* the days */}
          {isLoading && !data ? (
            <Loader className="space-y-3">
              <Loader.Item height="72px" />
              <Loader.Item height="72px" />
              <Loader.Item height="72px" />
            </Loader>
          ) : days.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-subtle px-6 py-12 text-center">
              <p className="text-14 font-medium text-primary">
                {query || action || type || actor ? "Nothing matches" : "No activity yet"}
              </p>
              <p className="mt-1 text-13 text-tertiary">
                {query || action || type || actor
                  ? "Try clearing the filters."
                  : "Changes made in the workspace appear here, grouped by month and day, for six months."}
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {months.map((month) => (
                <MonthGroup
                  key={month.month}
                  month={month}
                  days={days.filter((day) => day.date.startsWith(month.month))}
                  isOpen={openMonths.has(month.month)}
                  onToggle={() => toggleMonth(month.month)}
                >
                  {(day) => (
                    <DayAccordion
                      key={day.date}
                      workspaceSlug={workspaceSlug}
                      day={day}
                      filters={filters}
                      isOpen={open.has(day.date)}
                      onToggle={() => toggle(day.date)}
                    />
                  )}
                </MonthGroup>
              ))}
              <p className="pt-2 text-center text-11 text-tertiary">
                The activity log keeps the last {data?.retention_months ?? 6} months
                {data?.since ? ` (since ${formatDate(`${data.since}T12:00:00`)})` : ""} · times in{" "}
                {data?.timezone ?? "your time zone"}
              </p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
