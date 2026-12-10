import { useState } from "react";
import { observer } from "mobx-react";
import { ClipboardCheck, Eye, EyeOff, Pencil } from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TQaTab, TQaTracker } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { useGlobalTeams } from "@/components/project-teamspaces/global/use-global-teams";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { qaErrorMessage } from "./helpers";
import { useQaTrackers } from "./workspace-settings";

const TABS: { key: TQaTab; label: string; testCases?: boolean }[] = [
  { key: "overview", label: "Overview", testCases: true },
  { key: "cases", label: "Test cases", testCases: true },
  { key: "runs", label: "Test runs", testCases: true },
  { key: "issues", label: "Issues" },
  { key: "report", label: "Report" },
  { key: "intake", label: "Intake" },
];

type TLevel = "none" | "view" | "edit";
type TPermissions = TQaTracker["permissions"];

const LEVELS: { key: TLevel; label: string; hint: string; icon: LucideIcon; active: string }[] = [
  { key: "none", label: "Hidden", hint: "tab not shown", icon: EyeOff, active: "bg-layer-3 text-primary" },
  { key: "view", label: "View", hint: "read only", icon: Eye, active: "bg-accent-primary/15 text-accent-primary" },
  { key: "edit", label: "Edit", hint: "can change", icon: Pencil, active: "bg-success-subtle text-success-primary" },
];

class KeepError extends Error {}

/** Hidden / View / Edit as one choice (edit includes view) */
function LevelPicker(props: {
  value: TLevel | null;
  onChange: (level: TLevel) => void;
  label: string;
  disabled?: boolean;
}) {
  const { value, onChange, label, disabled } = props;
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={cn(
        "inline-flex flex-shrink-0 items-center gap-0.5 rounded-lg border border-subtle bg-layer-1 p-0.5",
        disabled && "opacity-60"
      )}
    >
      {LEVELS.map((level) => {
        const checked = value === level.key;
        const Icon = level.icon;
        return (
          <button
            key={level.key}
            type="button"
            role="radio"
            aria-checked={checked}
            disabled={disabled}
            onClick={() => !checked && onChange(level.key)}
            className={cn(
              "flex items-center gap-1 rounded-md px-2 py-0.5 text-11 font-medium transition-colors disabled:cursor-not-allowed",
              checked ? level.active : "text-tertiary hover:bg-layer-2 hover:text-secondary"
            )}
          >
            <Icon className="size-3" />
            {level.label}
          </button>
        );
      })}
    </div>
  );
}

/**
 * Settings → Teamspaces → Permissions → Issue tracker: what this teamspace may see and change in each tracker's tabs,
 * as one choice per tab (Hidden, View or Edit). The same rules as each tracker's own Permissions, seen from one
 * teamspace: a tab whose list is empty is open to every teamspace. Saved at once.
 */
export const TeamspaceTrackerPermissions = observer(function TeamspaceTrackerPermissions(props: {
  workspaceSlug: string;
  teamId: string;
  readOnly: boolean;
}) {
  const { workspaceSlug, teamId, readOnly } = props;
  const { data: trackers, mutate } = useQaTrackers(workspaceSlug);
  const { teams } = useGlobalTeams(workspaceSlug);
  const [saving, setSaving] = useState<string | null>(null);

  const levelOf = (permissions: TPermissions, tab: TQaTab): TLevel => {
    const view = permissions?.[tab]?.view ?? [];
    const edit = permissions?.[tab]?.edit ?? [];
    // edit includes view; with no edit list, whoever views may edit
    const canView = !view.length || view.includes(teamId) || edit.includes(teamId);
    const canEdit = edit.length ? edit.includes(teamId) : canView;
    return canEdit ? "edit" : canView ? "view" : "none";
  };

  /** The tab's lists with this teamspace at `level`; KeepError when no other teamspace would keep the tab. */
  const withLevel = (permissions: TPermissions, tab: TQaTab, level: TLevel, trackerName: string) => {
    const others = teams.map((t) => t.id).filter((id) => id !== teamId);
    let view = [...(permissions?.[tab]?.view ?? [])];
    let edit = [...(permissions?.[tab]?.edit ?? [])];
    const keep = (right: string) =>
      new KeepError(`Another teamspace has to ${right} ${trackerName}. Choose one in the tracker's settings.`);
    if (level !== "none" && view.length && !view.includes(teamId)) view.push(teamId);
    if (level === "edit") {
      if (edit.length && !edit.includes(teamId)) edit.push(teamId);
    } else if (levelOf(permissions, tab) === "edit") {
      // stop editing: an open edit list goes to everyone else who sees the tab
      const editors = edit.length ? edit : view.length ? view : others;
      edit = editors.filter((id) => id !== teamId);
      if (!edit.length) throw keep("edit");
    }
    if (level === "none") {
      view = view.length ? view.filter((id) => id !== teamId) : others;
      if (!view.length) throw keep("see");
    }
    return { view, edit };
  };

  /** Put this teamspace at `level` in the given tabs of a tracker, in one save. */
  const setLevel = async (tracker: TQaTracker, tabs: TQaTab[], level: TLevel) => {
    // a copy of the tracker's lists, changed tab by tab
    const permissions: TPermissions = { ...tracker.permissions };
    try {
      for (const tab of tabs) {
        if (levelOf(permissions, tab) === level) continue;
        permissions[tab] = withLevel(permissions, tab, level, tracker.name);
      }
    } catch (error) {
      if (!(error instanceof KeepError)) throw error;
      setToast({ type: TOAST_TYPE.ERROR, title: "Not changed", message: error.message });
      return;
    }
    setSaving(tracker.id);
    try {
      await mutate(await qaService.updateTracker(workspaceSlug, tracker.id, { permissions }), { revalidate: false });
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: qaErrorMessage(error) });
    } finally {
      setSaving(null);
    }
  };

  if (!trackers?.length) return null;
  // the trackers this teamspace works come first
  const works = (tracker: TQaTracker) => tracker.team_ids.includes(teamId);
  const ordered = [...trackers.filter(works), ...trackers.filter((tracker) => !works(tracker))];

  return (
    <section className="overflow-hidden rounded-2xl border border-subtle bg-surface-1">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-subtle px-5 py-4">
        <div className="flex items-center gap-3">
          <span className="flex size-9 items-center justify-center rounded-lg bg-accent-subtle">
            <ClipboardCheck className="size-4 text-accent-primary" />
          </span>
          <div>
            <h3 className="text-14 font-semibold text-primary">Issue tracker</h3>
            <p className="text-12 text-tertiary">What it sees and changes in each tracker</p>
          </div>
        </div>
        <span className="flex flex-wrap items-center gap-3 text-11 text-tertiary">
          {LEVELS.map((level) => (
            <span key={level.key} className="flex items-center gap-1">
              <level.icon className="size-3" />
              <span className="font-medium text-secondary">{level.label}</span> {level.hint}
            </span>
          ))}
        </span>
      </div>

      <div className="grid gap-3 p-4 md:grid-cols-2">
        {ordered.map((tracker) => {
          const tabs = TABS.filter((tab) => !tab.testCases || tracker.has_test_cases);
          const levels = tabs.map((tab) => levelOf(tracker.permissions, tab.key));
          const common = levels.every((level) => level === levels[0]) ? levels[0] : null;
          const busy = saving === tracker.id;
          return (
            <div
              key={tracker.id}
              className={cn(
                "flex flex-col overflow-hidden rounded-xl border",
                works(tracker) ? "border-strong" : "border-subtle"
              )}
            >
              <div className="flex items-center gap-2.5 border-b border-subtle bg-layer-1/40 px-4 py-3">
                <span className="size-2.5 flex-shrink-0 rounded-full" style={{ backgroundColor: tracker.color }} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-13 font-semibold text-primary">{tracker.name}</span>
                  <span className="block text-11 text-tertiary">
                    {works(tracker) ? "Works this tracker" : common ? "Every tab" : "Mixed"}
                  </span>
                </span>
                <LevelPicker
                  label={`Every tab in ${tracker.name}`}
                  value={common}
                  disabled={readOnly || busy}
                  onChange={(level) =>
                    void setLevel(
                      tracker,
                      tabs.map((tab) => tab.key),
                      level
                    )
                  }
                />
              </div>
              <ul className="flex flex-col py-1.5">
                {tabs.map((tab, index) => (
                  <li key={tab.key} className="flex items-center justify-between gap-3 px-4 py-1">
                    <span className={cn("text-13", levels[index] === "none" ? "text-placeholder" : "text-secondary")}>
                      {tab.label}
                    </span>
                    <LevelPicker
                      label={`${tab.label} in ${tracker.name}`}
                      value={levels[index]}
                      disabled={readOnly || busy}
                      onChange={(level) => void setLevel(tracker, [tab.key], level)}
                    />
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </section>
  );
});
