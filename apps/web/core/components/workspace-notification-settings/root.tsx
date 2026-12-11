import { useMemo, useState } from "react";
import useSWR from "swr";
import {
  Bug,
  CalendarClock,
  AtSign,
  ClipboardList,
  Bell,
  CircleCheckBig,
  Mail,
  MessageSquare,
  Search,
  Send,
  SlidersHorizontal,
  Workflow,
  UserRoundX,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Avatar, Checkbox, Loader, ToggleSwitch } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// services
import type {
  TNotificationCategory,
  TNotificationChannel,
  TNotificationSettingsUpdate,
  TPolicyCategory,
  TWorkspaceNotificationSettings,
} from "@/services/workspace-notification-settings.service";
import { workspaceNotificationSettingsService } from "@/services/workspace-notification-settings.service";
// local
import { DailyReportChip } from "./daily-report-chip";

const CATEGORY: Record<TPolicyCategory, { label: string; short: string; hint: string; icon: LucideIcon }> = {
  property_change: {
    label: "Property changes",
    short: "Properties",
    hint: "Assignees, priority, dates, labels, cycles and other fields of work items people follow",
    icon: SlidersHorizontal,
  },
  state_change: {
    label: "State changes",
    short: "States",
    hint: "A work item people follow moves to another state",
    icon: Workflow,
  },
  issue_completed: {
    label: "Completed work items",
    short: "Completed",
    hint: "A work item people follow is completed",
    icon: CircleCheckBig,
  },
  comment: {
    label: "Comments",
    short: "Comments",
    hint: "New comments on work items people follow",
    icon: MessageSquare,
  },
  mention: {
    label: "Mentions",
    short: "Mentions",
    hint: "Someone is @mentioned in a work item, comment, page or teamspace discussion",
    icon: AtSign,
  },
  deadline: {
    label: "Missed deadlines",
    short: "Deadlines",
    hint: "A deadline is missed, a delay justification or due date change waits for someone, or it was decided",
    icon: CalendarClock,
  },
  deadline_report: {
    label: "Daily missed-deadline report",
    short: "Daily report",
    hint: "At 6 PM, one message listing the work items that missed their deadline that day",
    icon: ClipboardList,
  },
  defect: {
    label: "Assigned defects",
    short: "Defects",
    hint: "A defect or ticket in the Issue tracker is assigned to someone",
    icon: Bug,
  },
  idle_people: {
    label: "Idle people",
    short: "Idle",
    hint: "Team leads and directors hear who in their teamspace became idle, at the time set above",
    icon: UserRoundX,
  },
};
const CHANNELS: { key: TNotificationChannel; label: string; icon: LucideIcon }[] = [
  { key: "in_app", label: "In-app", icon: Bell },
  { key: "email", label: "Email", icon: Mail },
  // for members who connected Telegram (profile settings); mentions only until turned on here
  { key: "telegram", label: "Telegram", icon: Send },
];

const errorMessage = (error: unknown) =>
  (error as { error?: string } | undefined)?.error ?? "The setting couldn't be changed.";

/**
 * Workspace Settings, Notifications (admins only): which kinds of event send in-app notifications and emails, and
 * which of them each member is notified about. Members can't change their own settings; admins do, one by one or in
 * bulk. The backend enforces both when it sends notifications.
 */
export function WorkspaceNotificationSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, error, isLoading, mutate } = useSWR(`WORKSPACE_NOTIFICATION_SETTINGS_${workspaceSlug}`, () =>
    workspaceNotificationSettingsService.fetchSettings(workspaceSlug)
  );
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [bulkCategory, setBulkCategory] = useState<TNotificationCategory | "all">("all");
  const [busy, setBusy] = useState<string | null>(null);

  const visible = useMemo(() => {
    const text = query.trim().toLowerCase();
    return (data?.members ?? []).filter(
      (member) =>
        !text ||
        [member.display_name, member.full_name, member.email].some((part) => part?.toLowerCase().includes(text))
    );
  }, [data?.members, query]);

  if (isLoading) {
    return (
      <Loader className="space-y-3">
        <Loader.Item height="220px" />
        <Loader.Item height="320px" />
      </Loader>
    );
  }
  if (error || !data) {
    return (
      <p className="rounded-xl border border-subtle bg-layer-1 px-4 py-6 text-center text-13 text-tertiary">
        The notification settings couldn&apos;t be loaded. Only workspace admins can see them.
      </p>
    );
  }

  const categories = data.categories;
  const save = async (key: string, update: TNotificationSettingsUpdate, done: string) => {
    setBusy(key);
    try {
      const next: TWorkspaceNotificationSettings = await workspaceNotificationSettingsService.updateSettings(
        workspaceSlug,
        update
      );
      await mutate(next, { revalidate: false });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Saved", message: done });
      return true;
    } catch (saveError) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: errorMessage(saveError) });
      return false;
    } finally {
      setBusy(null);
    }
  };

  const bulk = async (value: boolean) => {
    const flags = Object.fromEntries(
      (bulkCategory === "all" ? categories : [bulkCategory]).map((category) => [category, value])
    );
    const ok = await save(
      "bulk",
      { member_ids: [...selected], preferences: flags },
      `${value ? "Turned on" : "Turned off"} ${bulkCategory === "all" ? "all notifications" : CATEGORY[bulkCategory].label.toLowerCase()} for ${selected.size} ${selected.size === 1 ? "member" : "members"}.`
    );
    if (ok) setSelected(new Set());
  };

  const visibleIds = visible.map((member) => member.id);
  const allVisibleSelected = visibleIds.length > 0 && visibleIds.every((id) => selected.has(id));

  return (
    <div className="flex flex-col gap-6">
      {/* the workspace policy */}
      <section className="rounded-xl border border-subtle bg-layer-1" aria-labelledby="notification-policy">
        <div className="border-b border-subtle p-4 sm:p-5">
          <h3 id="notification-policy" className="text-14 font-medium text-primary">
            What sends notifications
          </h3>
          <p className="mt-1 text-12 text-tertiary">
            For the whole workspace. A notification is sent only when it is on here and in the member&apos;s own
            settings below. Telegram reaches members who connected it in their profile settings.
          </p>
        </div>
        <div className="grid grid-cols-[minmax(0,1fr)_72px_72px_72px] items-center gap-x-2 px-4 py-2 text-11 font-medium text-tertiary uppercase sm:px-5">
          <span>Event</span>
          {CHANNELS.map((channel) => (
            <span key={channel.key} className="flex items-center justify-center gap-1">
              <channel.icon className="h-3 w-3" /> {channel.label}
            </span>
          ))}
        </div>
        <ul>
          {(data.policy_categories ?? categories).map((category) => {
            const meta = CATEGORY[category];
            return (
              <li
                key={category}
                className="grid grid-cols-[minmax(0,1fr)_72px_72px_72px] items-center gap-x-2 border-t border-subtle px-4 py-3 sm:px-5"
              >
                <div className="flex min-w-0 items-start gap-2.5">
                  <meta.icon className="mt-0.5 h-4 w-4 flex-shrink-0 text-secondary" />
                  <div className="min-w-0">
                    <p className="text-13 font-medium text-primary">{meta.label}</p>
                    <p className="text-11 text-tertiary">{meta.hint}</p>
                  </div>
                </div>
                {CHANNELS.map((channel) => {
                  const value = data.policy[channel.key][category] ?? true;
                  return (
                    <span key={channel.key} className="flex justify-center">
                      <ToggleSwitch
                        value={value}
                        size="sm"
                        disabled={busy !== null}
                        label={`${channel.label} notifications for ${meta.label.toLowerCase()}`}
                        onChange={() =>
                          void save(
                            `policy-${channel.key}-${category}`,
                            { policy: { [channel.key]: { [category]: !value } } },
                            `${channel.label} notifications for ${meta.label.toLowerCase()} ${value ? "turned off" : "turned on"}.`
                          )
                        }
                      />
                    </span>
                  );
                })}
              </li>
            );
          })}
        </ul>
      </section>

      {/* members */}
      <section className="rounded-xl border border-subtle bg-layer-1" aria-labelledby="member-notifications">
        <div className="flex flex-col gap-3 border-b border-subtle p-4 sm:flex-row sm:items-end sm:justify-between sm:p-5">
          <div>
            <h3 id="member-notifications" className="text-14 font-medium text-primary">
              What each member is notified about
            </h3>
            <p className="mt-1 text-12 text-tertiary">
              Members can see these in their profile but only admins can change them.
            </p>
          </div>
          <label className="relative flex w-full items-center sm:max-w-xs">
            <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-placeholder" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search members"
              aria-label="Search members"
              className="w-full rounded-md border border-subtle bg-surface-1 py-1.5 pr-2 pl-8 text-13 text-primary outline-none placeholder:text-placeholder focus:border-strong"
            />
          </label>
        </div>

        {selected.size > 0 && (
          <div className="flex flex-wrap items-center gap-2 border-b border-subtle bg-accent-primary/5 px-4 py-2 sm:px-5">
            <span className="mr-auto text-12 font-medium text-primary">{selected.size} selected</span>
            <select
              value={bulkCategory}
              onChange={(event) => setBulkCategory(event.target.value as TNotificationCategory | "all")}
              aria-label="Which notifications"
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1 text-12 text-primary"
            >
              <option value="all">All notifications</option>
              {categories.map((category) => (
                <option key={category} value={category}>
                  {CATEGORY[category].label}
                </option>
              ))}
            </select>
            <Button size="sm" disabled={busy !== null} onClick={() => void bulk(true)}>
              Turn on
            </Button>
            <Button variant="secondary" size="sm" disabled={busy !== null} onClick={() => void bulk(false)}>
              Turn off
            </Button>
            <Button variant="link" size="sm" onClick={() => setSelected(new Set())}>
              Clear
            </Button>
          </div>
        )}

        <div className="flex items-center gap-3 border-b border-subtle px-4 py-2 text-11 font-medium text-tertiary uppercase sm:px-5">
          <Checkbox
            checked={allVisibleSelected}
            indeterminate={!allVisibleSelected && visibleIds.some((id) => selected.has(id))}
            disabled={visibleIds.length === 0}
            aria-label="Select all shown members"
            onChange={() =>
              setSelected((current) => {
                const next = new Set(current);
                if (allVisibleSelected) visibleIds.forEach((id) => next.delete(id));
                else visibleIds.forEach((id) => next.add(id));
                return next;
              })
            }
          />
          <span className="flex-1">Member</span>
          <span className="hidden lg:block">Notified about</span>
        </div>

        {visible.length === 0 ? (
          <p className="px-4 py-8 text-center text-13 text-tertiary">No members match.</p>
        ) : (
          <ul>
            {visible.map((member) => (
              <li
                key={member.id}
                className="flex flex-col gap-2 border-b border-subtle px-4 py-3 last:border-b-0 sm:px-5 lg:flex-row lg:items-center"
              >
                <div className="flex min-w-0 flex-1 items-center gap-3">
                  <Checkbox
                    checked={selected.has(member.id)}
                    aria-label={`Select ${member.display_name}`}
                    onChange={() =>
                      setSelected((current) => {
                        const next = new Set(current);
                        if (next.has(member.id)) next.delete(member.id);
                        else next.add(member.id);
                        return next;
                      })
                    }
                  />
                  <Avatar name={member.display_name} src={getFileURL(member.avatar)} size="md" />
                  <div className="min-w-0">
                    <p className="truncate text-13 font-medium text-primary">
                      {member.full_name || member.display_name}
                    </p>
                    <p className="truncate text-11 text-tertiary">{member.email}</p>
                  </div>
                </div>
                <div
                  className="flex flex-wrap gap-1.5 pl-8 lg:pl-0"
                  role="group"
                  aria-label={`${member.display_name}'s notifications`}
                >
                  {categories.map((category) => {
                    const on = member.preferences[category];
                    const meta = CATEGORY[category];
                    return (
                      <button
                        key={category}
                        type="button"
                        aria-pressed={on}
                        title={`${meta.label}: ${on ? "on" : "off"}`}
                        disabled={busy !== null}
                        onClick={() =>
                          void save(
                            `member-${member.id}-${category}`,
                            { member_ids: [member.id], preferences: { [category]: !on } },
                            `${meta.label} ${on ? "turned off" : "turned on"} for ${member.full_name || member.display_name}.`
                          )
                        }
                        className={cn(
                          "flex items-center gap-1 rounded-full border px-2 py-0.5 text-11 transition-colors disabled:opacity-60",
                          on
                            ? "border-accent-strong/40 bg-accent-primary/10 text-accent-primary"
                            : "border-subtle bg-surface-1 text-tertiary line-through"
                        )}
                      >
                        <meta.icon className="h-3 w-3" />
                        {meta.short}
                      </button>
                    );
                  })}
                  <DailyReportChip
                    memberName={member.full_name || member.display_name}
                    value={member.daily_report}
                    teamspaces={data.teamspaces ?? []}
                    disabled={busy !== null}
                    onChange={(next, done) =>
                      void save(
                        `member-${member.id}-daily-report`,
                        { daily_report: { ...next, member_id: member.id } },
                        done
                      )
                    }
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
