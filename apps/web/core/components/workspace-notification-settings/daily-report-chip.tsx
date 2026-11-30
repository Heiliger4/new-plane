import { Fragment } from "react";
import { Popover, Transition } from "@headlessui/react";
import { Check, ChevronDown, ClipboardList } from "lucide-react";
// plane imports
import { ToggleSwitch } from "@plane/ui";
import { cn } from "@plane/utils";
// services
import type { TDailyReportSetting } from "@/services/workspace-notification-settings.service";

type Props = {
  memberName: string;
  value: TDailyReportSetting;
  teamspaces: { id: string; name: string }[];
  disabled: boolean;
  onChange: (next: TDailyReportSetting, done: string) => void;
};

/** What the chip says: the usual report, what it adds, or off. */
function summary(value: TDailyReportSetting, teamspaces: Props["teamspaces"]) {
  const extra = value.all_teamspaces
    ? "every team"
    : value.teamspace_ids.length === 1
      ? (teamspaces.find((team) => team.id === value.teamspace_ids[0])?.name ?? "1 team")
      : value.teamspace_ids.length > 1
        ? `${value.teamspace_ids.length} teams`
        : null;
  if (!value.own && !extra) return { on: false, text: "Daily report" };
  if (!extra) return { on: true, text: "Daily report" };
  return { on: true, text: value.own ? `Daily report + ${extra}` : `Daily report: ${extra}` };
}

/**
 * One person's evening report of missed deadlines: their usual one (their own work items and their people's) on or
 * off, plus every teamspace's or chosen teamspaces' missed work items.
 */
export function DailyReportChip(props: Props) {
  const { memberName, value, teamspaces, disabled, onChange } = props;
  const { on, text } = summary(value, teamspaces);

  const toggleTeam = (teamId: string) => {
    const chosen = value.teamspace_ids.includes(teamId);
    const name = teamspaces.find((team) => team.id === teamId)?.name ?? "That teamspace";
    onChange(
      {
        ...value,
        teamspace_ids: chosen ? value.teamspace_ids.filter((id) => id !== teamId) : [...value.teamspace_ids, teamId],
      },
      `${memberName} ${chosen ? "no longer gets" : "now gets"} ${name}'s daily report.`
    );
  };

  return (
    <Popover className="relative">
      <Popover.Button
        disabled={disabled}
        title="Daily missed-deadline report"
        className={cn(
          "flex items-center gap-1 rounded-full border px-2 py-0.5 text-11 transition-colors disabled:opacity-60",
          on
            ? "border-accent-strong/40 bg-accent-primary/10 text-accent-primary"
            : "border-subtle bg-surface-1 text-tertiary line-through"
        )}
      >
        <ClipboardList className="h-3 w-3" />
        <span className="max-w-40 truncate">{text}</span>
        <ChevronDown className="h-3 w-3" />
      </Popover.Button>
      <Transition
        as={Fragment}
        enter="transition ease-out duration-100"
        enterFrom="opacity-0 translate-y-1"
        enterTo="opacity-100 translate-y-0"
        leave="transition ease-in duration-75"
        leaveFrom="opacity-100"
        leaveTo="opacity-0"
      >
        <Popover.Panel className="absolute right-0 z-20 mt-1.5 w-72 rounded-lg border border-subtle bg-surface-1 shadow-raised-200">
          <p className="border-b border-subtle px-3 py-2 text-12 font-medium text-primary">
            {memberName}&apos;s daily report
            <span className="font-normal block text-11 text-tertiary">At 6 PM, one message a day</span>
          </p>
          <div className="flex items-center justify-between gap-3 px-3 py-2.5">
            <span>
              <span className="block text-12 text-primary">Their own work items</span>
              <span className="block text-11 text-tertiary">And their people&apos;s, as lead, director or CTO</span>
            </span>
            <ToggleSwitch
              value={value.own}
              size="sm"
              disabled={disabled}
              onChange={() =>
                onChange(
                  { ...value, own: !value.own },
                  `${memberName}'s own daily report turned ${value.own ? "off" : "on"}.`
                )
              }
            />
          </div>
          <div className="flex items-center justify-between gap-3 border-t border-subtle px-3 py-2.5">
            <span>
              <span className="block text-12 text-primary">Every teamspace</span>
              <span className="block text-11 text-tertiary">All the work items missed in the workspace</span>
            </span>
            <ToggleSwitch
              value={value.all_teamspaces}
              size="sm"
              disabled={disabled}
              onChange={() =>
                onChange(
                  { ...value, all_teamspaces: !value.all_teamspaces },
                  `${memberName} ${value.all_teamspaces ? "no longer gets" : "now gets"} every teamspace's daily report.`
                )
              }
            />
          </div>
          {!value.all_teamspaces && teamspaces.length > 0 && (
            <div className="border-t border-subtle py-1.5">
              <p className="px-3 pb-1 text-11 font-medium tracking-wide text-tertiary uppercase">Or these teamspaces</p>
              <ul className="max-h-56 overflow-y-auto">
                {teamspaces.map((team) => {
                  const chosen = value.teamspace_ids.includes(team.id);
                  return (
                    <li key={team.id}>
                      <button
                        type="button"
                        disabled={disabled}
                        aria-pressed={chosen}
                        onClick={() => toggleTeam(team.id)}
                        className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-12 text-secondary hover:bg-layer-1 disabled:opacity-60"
                      >
                        <span
                          className={cn(
                            "grid size-3.5 flex-shrink-0 place-items-center rounded-sm border",
                            chosen ? "border-accent-primary bg-accent-primary text-on-color" : "border-strong"
                          )}
                        >
                          {chosen && <Check className="size-2.5" />}
                        </span>
                        <span className="truncate">{team.name}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </Popover.Panel>
      </Transition>
    </Popover>
  );
}
