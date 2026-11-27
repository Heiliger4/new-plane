import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowLeftRight,
  Check,
  ChevronDown,
  Eye,
  FileStack,
  Info,
  Layers3,
  Loader2,
  Lock,
  Move,
  PenLine,
  Pencil,
  Plus,
  RotateCcw,
  Settings2,
  ShieldCheck,
  Sparkles,
  Trash2,
  User,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TWorkItemPermissionKey, TWorkItemPermissions, TWorkItemProperty } from "@plane/types";
import { Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
// local
import { refreshFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
import type { TWhose } from "./work-item-access";
import {
  ALWAYS_ON_PERMISSIONS,
  PROPERTY_GROUPS,
  SIMPLE_ROWS,
  WORK_ITEM_PERMISSION_PRESETS,
  clonePermissions,
  countPermissions,
  matchingPreset,
  teamWorkItemPermissions,
  withGroupsFromFields,
} from "./work-item-access";
import { globalTeamService, useGlobalTeams } from "./use-global-teams";

const ROW_ICONS: Record<string, LucideIcon> = {
  create: Plus,
  view: Eye,
  edit: Pencil,
  move: ArrowLeftRight,
  delete: Trash2,
};
const WHOSE: TWhose[] = ["own", "others"];

/** The presets as cards: what each one means at a glance */
const PRESET_CARDS: Record<string, { icon: LucideIcon; blurb: string }> = {
  full: { icon: Sparkles, blurb: "Everything" },
  no_delete: { icon: PenLine, blurb: "No deleting" },
  move: { icon: Move, blurb: "State and assignees" },
  view: { icon: Eye, blurb: "Read only" },
};

type TOptions = { is_default: boolean; can_decide_intake: boolean; appear_on_dashboard: boolean };

const errorMessage = (error: unknown) =>
  (error as { error?: string } | undefined)?.error ?? "The permissions could not be saved.";

const whoseLabel = (whose: TWhose) => (whose === "own" ? "own" : "others'");

/** One box of the matrix: a pill that reads Allowed / Off (or All / Some / None for a group) */
function Pill(props: {
  state: "on" | "off" | "some";
  label: string;
  /** shown beside the switch, e.g. "6/7" for a group that is partly on */
  caption?: string;
  disabled?: boolean;
  locked?: boolean;
  onToggle?: () => void;
}) {
  const { state, label, caption, disabled, locked, onToggle } = props;
  return (
    <span className="inline-flex items-center gap-2">
      <button
        type="button"
        role="switch"
        aria-checked={state === "some" ? "mixed" : state === "on"}
        aria-label={label}
        title={locked ? "Viewing can't be switched off yet" : undefined}
        disabled={disabled}
        onClick={onToggle}
        className={cn(
          "relative inline-flex h-6 w-11 flex-shrink-0 items-center rounded-full shadow-[inset_0_1px_3px_rgba(0,0,0,0.25)] transition-colors duration-200",
          {
            "bg-accent-primary": state === "on",
            "bg-accent-primary/50": state === "some",
            "bg-layer-3": state === "off",
            "cursor-pointer": !disabled,
            "cursor-not-allowed opacity-60": disabled,
          }
        )}
      >
        <span
          className={cn(
            "grid size-5 place-items-center rounded-full bg-white shadow-[0_2px_4px_rgba(0,0,0,0.3)] transition-transform duration-200",
            {
              "translate-x-[22px]": state === "on",
              "translate-x-[12px]": state === "some",
              "translate-x-0.5": state === "off",
            }
          )}
        >
          {locked && <Lock className="size-2.5 text-placeholder" />}
        </span>
      </button>
      {caption && <span className="w-7 text-11 font-medium text-tertiary">{caption}</span>}
    </span>
  );
}

function SectionHeading(props: { icon: LucideIcon; title: string; description: string; right?: React.ReactNode }) {
  const { icon: Icon, title, description, right } = props;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-subtle px-5 py-4">
      <div className="flex items-center gap-3">
        <span className="flex size-9 items-center justify-center rounded-lg bg-accent-subtle">
          <Icon className="size-4 text-accent-primary" />
        </span>
        <div>
          <h3 className="text-14 font-semibold text-primary">{title}</h3>
          <p className="text-12 text-tertiary">{description}</p>
        </div>
      </div>
      {right}
    </div>
  );
}

const rowTitle = (icon: LucideIcon, label: string, description: string) => {
  const Icon = icon;
  return (
    <span className="flex items-center gap-3">
      <span className="flex size-9 flex-shrink-0 items-center justify-center rounded-lg border border-subtle bg-layer-1">
        <Icon className="size-4 text-secondary" />
      </span>
      <span className="min-w-0">
        <span className="block text-13 font-medium text-primary">{label}</span>
        <span className="block text-12 text-tertiary">{description}</span>
      </span>
    </span>
  );
};

/**
 * Settings → Teamspaces → Permissions: what a teamspace's people may do with their own work items (created by or
 * assigned to them) and with others', down to each property, plus the teamspace's other switches.
 */
export const TeamspacePermissions = observer(function TeamspacePermissions(props: {
  workspaceSlug: string;
  teamId: string;
}) {
  const { workspaceSlug, teamId } = props;
  const { getTeam, isLoading, mutate } = useGlobalTeams(workspaceSlug);
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const team = getTeam(teamId);

  const saved = useMemo(() => (team ? teamWorkItemPermissions(team) : null), [team]);
  const [permissions, setPermissions] = useState<TWorkItemPermissions | null>(null);
  const [options, setOptions] = useState<TOptions | null>(null);
  const [saving, setSaving] = useState(false);
  const [open, setOpen] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!team || !saved) return;
    setPermissions(clonePermissions(saved));
    setOptions({
      is_default: team.is_default,
      can_decide_intake: team.can_decide_intake,
      appear_on_dashboard: team.appear_on_dashboard,
    });
  }, [team, saved]);

  if (!team || !permissions || !options || !saved) {
    if (!isLoading && !team)
      return <p className="text-13 text-tertiary">This teamspace doesn&apos;t exist any more.</p>;
    return (
      <Loader className="mx-auto max-w-4xl space-y-3">
        <Loader.Item height="80px" />
        <Loader.Item height="140px" />
        <Loader.Item height="360px" />
      </Loader>
    );
  }

  const readOnly = !isAdmin;
  const preset = matchingPreset(permissions);
  const { selected, total } = countPermissions(permissions);
  // how many switches differ from what is saved (for the save bar)
  const changeCount =
    SIMPLE_ROWS.flatMap((row) => [row.own, row.others])
      .filter((key): key is TWorkItemPermissionKey => !!key)
      .filter((key) => permissions[key] !== saved[key]).length +
    (Object.keys(permissions.fields) as TWorkItemProperty[]).reduce(
      (count, property) =>
        count + WHOSE.filter((whose) => permissions.fields[property][whose] !== saved.fields[property][whose]).length,
      0
    ) +
    (["is_default", "can_decide_intake", "appear_on_dashboard"] as const).filter((key) => options[key] !== team[key])
      .length;
  const dirty = changeCount > 0;

  const update = (change: (next: TWorkItemPermissions) => void) => {
    const next = clonePermissions(permissions);
    change(next);
    setPermissions(withGroupsFromFields(next));
  };
  const setKey = (key: TWorkItemPermissionKey, value: boolean) => update((next) => (next[key] = value));
  const setProperty = (property: TWorkItemProperty, whose: TWhose, value: boolean) =>
    update((next) => (next.fields[property][whose] = value));
  const setGroup = (properties: TWorkItemProperty[], whose: TWhose, value: boolean) =>
    update((next) => properties.forEach((property) => (next.fields[property][whose] = value)));
  const setAll = (value: boolean) =>
    update((next) => {
      for (const row of SIMPLE_ROWS) {
        next[row.own] = value || ALWAYS_ON_PERMISSIONS.includes(row.own);
        if (row.others) next[row.others] = value || ALWAYS_ON_PERMISSIONS.includes(row.others);
      }
      for (const property of Object.keys(next.fields) as TWorkItemProperty[])
        next.fields[property] = { own: value, others: value };
    });
  const resetToSaved = () => {
    setPermissions(clonePermissions(saved));
    setOptions({
      is_default: team.is_default,
      can_decide_intake: team.can_decide_intake,
      appear_on_dashboard: team.appear_on_dashboard,
    });
  };

  const save = async () => {
    setSaving(true);
    try {
      const next = await globalTeamService.updateGlobalTeam(workspaceSlug, team.id, {
        work_item_permissions: permissions,
        ...options,
      });
      await mutate(next, { revalidate: false });
      await refreshFeaturePermissions(workspaceSlug);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Saved", message: `${team.name}'s permissions are saved.` });
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: errorMessage(error) });
    } finally {
      setSaving(false);
    }
  };

  const percent = Math.round((selected / total) * 100);

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 pb-10">
      <Link
        href={`/${workspaceSlug}/settings/teamspaces`}
        className="flex w-fit items-center gap-1 text-12 text-tertiary hover:text-primary"
      >
        <ArrowLeft className="size-3.5" /> Teamspaces
      </Link>

      {/* hero: who this is for, and how much they can do */}
      <div className="relative overflow-hidden rounded-2xl border border-subtle bg-gradient-to-br from-accent-subtle via-surface-1 to-surface-1 p-6">
        <div className="flex flex-wrap items-center justify-between gap-5">
          <div className="flex items-center gap-4">
            <span className="flex size-14 items-center justify-center rounded-2xl bg-accent-primary shadow-raised-100">
              <ShieldCheck className="size-7 text-white" />
            </span>
            <div>
              <p className="tracking-wider text-11 font-semibold text-accent-primary uppercase">
                Teamspace permissions
              </p>
              <h2 className="text-22 font-semibold text-primary">{team.name}</h2>
              <p className="text-13 text-tertiary">
                {team.member_ids.length} {team.member_ids.length === 1 ? "person" : "people"} ·{" "}
                <span className="font-medium text-primary">{preset?.label ?? "Custom"}</span>
              </p>
            </div>
          </div>
          <div className="w-40">
            <p className="mb-1.5 text-right text-12 text-tertiary">
              <span className="font-medium text-primary">{selected}</span> / {total} on
            </p>
            <div className="h-2 overflow-hidden rounded-full bg-layer-2">
              <div className="h-full rounded-full bg-accent-primary transition-all" style={{ width: `${percent}%` }} />
            </div>
          </div>
        </div>
      </div>

      <p className="flex items-center gap-2 text-12 text-tertiary">
        <Info className="size-3.5" /> Admins always have full access.
      </p>

      {/* Work items */}
      <section className="overflow-hidden rounded-2xl border border-subtle bg-surface-1">
        <SectionHeading
          icon={FileStack}
          title="Work items"
          description="Theirs and everyone else's"
          right={
            !readOnly && (
              <span className="flex items-center gap-3 text-12">
                <button
                  type="button"
                  className="font-medium text-accent-primary hover:underline"
                  onClick={() => setAll(true)}
                >
                  Allow everything
                </button>
                <span className="text-placeholder">·</span>
                <button type="button" className="text-secondary hover:underline" onClick={() => setAll(false)}>
                  Clear all
                </button>
              </span>
            )
          }
        />

        {/* 1. start from a level */}
        {!readOnly && (
          <div className="border-b border-subtle px-5 py-4">
            <p className="mb-2.5 text-12 font-medium text-secondary">
              <span className="mr-1.5 inline-grid size-5 place-items-center rounded-full bg-layer-2 text-11">1</span>
              Start from a level
            </p>
            <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
              {WORK_ITEM_PERMISSION_PRESETS.map((option) => {
                const card = PRESET_CARDS[option.key];
                const active = preset?.key === option.key;
                return (
                  <button
                    key={option.key}
                    type="button"
                    onClick={() => setPermissions(clonePermissions(option.permissions))}
                    className={cn(
                      "group relative flex flex-col items-start gap-2 rounded-xl border p-3 text-left transition-all",
                      active
                        ? "border-accent-strong bg-accent-subtle shadow-raised-100"
                        : "border-subtle hover:-translate-y-0.5 hover:border-strong hover:shadow-raised-100"
                    )}
                  >
                    <span
                      className={cn(
                        "flex size-8 items-center justify-center rounded-lg",
                        active ? "bg-accent-primary text-white" : "bg-layer-1 text-secondary"
                      )}
                    >
                      <card.icon className="size-4" />
                    </span>
                    <span className="text-13 font-medium text-primary">{option.label}</span>
                    <span className="text-11 leading-4 text-tertiary">{card.blurb}</span>
                    {active && (
                      <span className="absolute top-2.5 right-2.5 grid size-5 place-items-center rounded-full bg-accent-primary">
                        <Check className="size-3 text-white" />
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
            {!preset && (
              <p className="mt-2 text-11 text-tertiary">
                <span className="font-medium text-accent-primary">Custom</span> level
              </p>
            )}
          </div>
        )}

        {/* 2. fine-tune */}
        <div className="px-5 pt-4 pb-1">
          <p className="text-12 font-medium text-secondary">
            {!readOnly && (
              <span className="mr-1.5 inline-grid size-5 place-items-center rounded-full bg-layer-2 text-11">2</span>
            )}
            {readOnly ? "What they can do" : "Fine-tune"}
          </p>
        </div>
        <div className="overflow-x-auto">
          <div className="min-w-[620px]">
            {/* column headings */}
            <div className="grid grid-cols-[1fr_150px_150px] items-center gap-2 px-5 py-2.5">
              <span className="text-11 font-semibold tracking-wide text-tertiary uppercase">Action</span>
              <span className="flex items-center justify-center gap-1.5 text-12 font-medium whitespace-nowrap text-primary">
                <User className="size-3.5 text-accent-primary" /> Their own
              </span>
              <span className="flex items-center justify-center gap-1.5 text-12 font-medium whitespace-nowrap text-primary">
                <Users className="size-3.5 text-success-primary" /> Everyone else&apos;s
              </span>
            </div>

            <div className="space-y-2 px-3 pb-4">
              {/* Create and View */}
              {SIMPLE_ROWS.slice(0, 2).map((row) => (
                <div
                  key={row.action}
                  className="grid grid-cols-[1fr_150px_150px] items-center gap-2 rounded-xl border border-subtle px-3 py-2.5 transition-colors hover:bg-layer-1/50"
                >
                  {rowTitle(ROW_ICONS[row.action], row.label, row.description)}
                  {WHOSE.map((whose) => {
                    const key = whose === "own" ? row.own : row.others;
                    const locked = !!key && ALWAYS_ON_PERMISSIONS.includes(key);
                    return (
                      <span key={whose} className="flex justify-center">
                        {key ? (
                          <Pill
                            state={permissions[key] ? "on" : "off"}
                            label={`${row.label} ${whoseLabel(whose)} work items`}
                            disabled={readOnly || locked}
                            locked={locked}
                            onToggle={() => setKey(key, !permissions[key])}
                          />
                        ) : (
                          <span className="text-placeholder">—</span>
                        )}
                      </span>
                    );
                  })}
                </div>
              ))}

              {/* Edit and Move: fold out to each property */}
              {PROPERTY_GROUPS.map((group) => {
                const keys = group.properties.map((property) => property.key);
                const counts = WHOSE.map((whose) => keys.filter((key) => permissions.fields[key][whose]).length);
                const isMixed = counts.some((count) => count > 0 && count < keys.length);
                const expanded = open[group.group] ?? isMixed;
                return (
                  <div key={group.group} className="overflow-hidden rounded-xl border border-subtle">
                    <div className="grid grid-cols-[1fr_150px_150px] items-center gap-2 px-3 py-2.5 transition-colors hover:bg-layer-1/50">
                      <button
                        type="button"
                        onClick={() => setOpen({ ...open, [group.group]: !expanded })}
                        className="flex items-center gap-2 text-left"
                        aria-expanded={expanded}
                      >
                        {rowTitle(ROW_ICONS[group.group], group.label, group.description)}
                        <span className="ml-1 flex items-center gap-1 rounded-full bg-layer-1 px-2 py-0.5 text-11 whitespace-nowrap text-tertiary">
                          <Layers3 className="size-3" />
                          {keys.length} properties
                          <ChevronDown className={cn("size-3 transition-transform", { "rotate-180": expanded })} />
                        </span>
                      </button>
                      {WHOSE.map((whose, index) => {
                        const count = counts[index];
                        const state = count === keys.length ? "on" : count === 0 ? "off" : "some";
                        return (
                          <span key={whose} className="flex justify-center">
                            <Pill
                              state={state}
                              caption={state === "some" ? `${count}/${keys.length}` : undefined}
                              label={`${group.label} every property, ${whoseLabel(whose)} work items`}
                              disabled={readOnly}
                              onToggle={() => setGroup(keys, whose, state !== "on")}
                            />
                          </span>
                        );
                      })}
                    </div>
                    {expanded && (
                      <div className="border-t border-subtle bg-layer-1/40 py-1">
                        {group.properties.map((property) => (
                          <div
                            key={property.key}
                            className="grid grid-cols-[1fr_150px_150px] items-center gap-2 px-3 py-1.5"
                          >
                            <span className="flex items-center gap-2 pl-12 text-13 text-secondary">
                              <span className="size-1.5 rounded-full bg-layer-3" />
                              {property.label}
                            </span>
                            {WHOSE.map((whose) => (
                              <span key={whose} className="flex justify-center">
                                <Pill
                                  state={permissions.fields[property.key][whose] ? "on" : "off"}
                                  label={`${property.label}, ${whoseLabel(whose)} work items`}
                                  disabled={readOnly}
                                  onToggle={() =>
                                    setProperty(property.key, whose, !permissions.fields[property.key][whose])
                                  }
                                />
                              </span>
                            ))}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}

              {/* Delete */}
              {SIMPLE_ROWS.slice(2).map((row) => (
                <div
                  key={row.action}
                  className="grid grid-cols-[1fr_150px_150px] items-center gap-2 rounded-xl border border-subtle px-3 py-2.5 transition-colors hover:bg-layer-1/50"
                >
                  {rowTitle(ROW_ICONS[row.action], row.label, row.description)}
                  {WHOSE.map((whose) => {
                    const key = whose === "own" ? row.own : row.others;
                    return (
                      <span key={whose} className="flex justify-center">
                        {key && (
                          <Pill
                            state={permissions[key] ? "on" : "off"}
                            label={`${row.label} ${whoseLabel(whose)} work items`}
                            disabled={readOnly}
                            onToggle={() => setKey(key, !permissions[key])}
                          />
                        )}
                      </span>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </div>
        <p className="border-t border-subtle bg-layer-1/40 px-5 py-2.5 text-11 text-tertiary">
          Their own = created by or assigned to them (delete: created by them).
        </p>
      </section>

      {/* the teamspace's other switches */}
      <section className="overflow-hidden rounded-2xl border border-subtle bg-surface-1">
        <SectionHeading icon={Settings2} title="Teamspace" description="Other settings" />
        {(
          [
            {
              key: "is_default",
              label: "Default teamspace",
              hint: "New people join it",
            },
            {
              key: "can_decide_intake",
              label: "Decides intake",
              hint: "Accept or decline intake work items",
            },
            {
              key: "appear_on_dashboard",
              label: "Appear on dashboard",
              hint: "Show it on the dashboard",
            },
          ] as { key: keyof TOptions; label: string; hint: string }[]
        ).map((option) => (
          <div
            key={option.key}
            className="flex items-center justify-between gap-4 border-t border-subtle px-5 py-3.5 first:border-t-0"
          >
            <span>
              <span className="block text-13 font-medium text-primary">{option.label}</span>
              <span className="block text-12 text-tertiary">{option.hint}</span>
            </span>
            <Pill
              state={options[option.key] ? "on" : "off"}
              label={option.label}
              disabled={readOnly}
              onToggle={() => setOptions({ ...options, [option.key]: !options[option.key] })}
            />
          </div>
        ))}
      </section>

      {/* only while something changed: a floating bar at the bottom of the window */}
      {!readOnly && dirty && (
        <div className="sticky bottom-5 z-10 mx-auto w-full max-w-lg">
          <div className="flex items-center gap-3 rounded-2xl border border-subtle bg-surface-1/95 p-2 pl-3 shadow-raised-200 backdrop-blur">
            <span className="grid size-9 flex-shrink-0 place-items-center rounded-xl bg-accent-subtle">
              <span className="text-13 font-semibold text-accent-primary">{changeCount}</span>
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-13 font-medium text-primary">Unsaved changes</span>
              <span className="block text-11 text-tertiary">
                {changeCount} {changeCount === 1 ? "switch" : "switches"} changed
              </span>
            </span>
            <button
              type="button"
              disabled={saving}
              onClick={resetToSaved}
              className="flex h-9 items-center gap-1.5 rounded-xl px-3 text-13 font-medium text-secondary transition-colors hover:bg-layer-1 hover:text-primary disabled:opacity-50"
            >
              <RotateCcw className="size-3.5" /> Discard
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => void save()}
              className="flex h-9 items-center gap-1.5 rounded-xl bg-accent-primary px-4 text-13 font-semibold text-white shadow-raised-100 transition-all hover:-translate-y-px hover:bg-accent-primary/90 disabled:opacity-60"
            >
              {saving ? <Loader2 className="size-3.5 animate-spin" /> : <Check className="size-3.5" />}
              {saving ? "Saving…" : "Save changes"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
});
