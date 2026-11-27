import { Fragment, useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowLeftRight,
  Eye,
  Info,
  Lock,
  Pencil,
  Plus,
  ShieldCheck,
  Trash2,
  User,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TWorkItemPermissionKey, TWorkItemPermissions, TWorkItemProperty } from "@plane/types";
import { Checkbox, Loader, ToggleSwitch } from "@plane/ui";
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

type TOptions = { is_default: boolean; can_decide_intake: boolean; appear_on_dashboard: boolean };

const errorMessage = (error: unknown) =>
  (error as { error?: string } | undefined)?.error ?? "The permissions could not be saved.";

function Box(props: {
  checked: boolean;
  indeterminate?: boolean;
  disabled?: boolean;
  label: string;
  onChange?: (checked: boolean) => void;
}) {
  const { checked, indeterminate, disabled, label, onChange } = props;
  return (
    <Checkbox
      // the box's own size: the tick is centred on the container
      containerClassName="size-4"
      checked={checked}
      indeterminate={indeterminate}
      disabled={disabled}
      aria-label={label}
      onChange={(event) => onChange?.(event.target.checked)}
    />
  );
}

const whoseLabel = (whose: TWhose) => (whose === "own" ? "own" : "others'");

const rowHeading = (icon: LucideIcon, label: string, description: string) => {
  const Icon = icon;
  return (
    <span className="flex items-center gap-3">
      <span className="flex size-9 flex-shrink-0 items-center justify-center rounded-lg border border-subtle bg-layer-1">
        <Icon className="size-4 text-secondary" />
      </span>
      <span>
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
      <Loader className="space-y-3">
        <Loader.Item height="60px" />
        <Loader.Item height="320px" />
      </Loader>
    );
  }

  const readOnly = !isAdmin;
  const preset = matchingPreset(permissions);
  const { selected, total } = countPermissions(permissions);
  const dirty =
    JSON.stringify(permissions) !== JSON.stringify(saved) ||
    options.is_default !== team.is_default ||
    options.can_decide_intake !== team.can_decide_intake ||
    options.appear_on_dashboard !== team.appear_on_dashboard;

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

  const simpleRow = (row: (typeof SIMPLE_ROWS)[number]) => (
    <tr key={row.action} className="border-t border-subtle">
      <td className="px-5 py-3.5">{rowHeading(ROW_ICONS[row.action], row.label, row.description)}</td>
      {WHOSE.map((whose) => {
        const key = whose === "own" ? row.own : row.others;
        const locked = !!key && ALWAYS_ON_PERMISSIONS.includes(key);
        return (
          <td key={whose} className="w-44 px-4 py-3.5">
            <span className="flex items-center justify-center gap-1.5">
              {key ? (
                <>
                  <Box
                    checked={permissions[key]}
                    disabled={readOnly || locked}
                    label={`${row.label} ${whoseLabel(whose)} work items`}
                    onChange={(value) => setKey(key, value)}
                  />
                  {locked && (
                    <span title="Viewing can't be switched off yet">
                      <Lock className="size-3 text-placeholder" />
                    </span>
                  )}
                </>
              ) : (
                <span className="text-placeholder">—</span>
              )}
            </span>
          </td>
        );
      })}
    </tr>
  );

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-5 pb-10">
      <Link
        href={`/${workspaceSlug}/settings/teamspaces`}
        className="flex w-fit items-center gap-1 text-12 text-tertiary hover:text-primary"
      >
        <ArrowLeft className="size-3.5" /> Teamspaces
      </Link>

      {/* header */}
      <div className="flex items-start gap-4">
        <span className="flex size-12 flex-shrink-0 items-center justify-center rounded-xl border border-accent-subtle bg-accent-subtle">
          <ShieldCheck className="size-6 text-accent-primary" />
        </span>
        <div className="min-w-0">
          <p className="tracking-wider text-11 font-semibold text-accent-primary uppercase">Teamspace permissions</p>
          <h2 className="text-20 font-semibold text-primary">{team.name}</h2>
          <p className="mt-0.5 text-13 text-tertiary">
            What its people can do with work items they created or are assigned to, and with everyone else&apos;s.
          </p>
        </div>
      </div>

      <div className="flex items-start gap-2.5 rounded-lg border border-subtle bg-layer-1 px-4 py-3 text-12 text-secondary">
        <Info className="mt-px size-4 flex-shrink-0 text-tertiary" />
        <span>
          <span className="font-medium text-primary">Workspace admins always have full access.</span> Project admins
          also set dates, the estimate and the priority in their projects, and delete any work item when deleting is
          allowed.
        </span>
      </div>

      {/* the grid */}
      <section className="overflow-hidden rounded-xl border border-subtle bg-surface-1">
        {!readOnly && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-subtle px-5 py-3">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-12 text-tertiary">Quick set</span>
              {WORK_ITEM_PERMISSION_PRESETS.map((option) => (
                <button
                  key={option.key}
                  type="button"
                  onClick={() => setPermissions(clonePermissions(option.permissions))}
                  className={cn("rounded-full border px-2.5 py-1 text-12 transition-colors", {
                    "border-accent-strong bg-accent-subtle font-medium text-accent-primary": preset?.key === option.key,
                    "border-subtle text-secondary hover:bg-layer-1": preset?.key !== option.key,
                  })}
                >
                  {option.label}
                </button>
              ))}
              {!preset && (
                <span className="rounded-full border border-accent-strong bg-accent-subtle px-2.5 py-1 text-12 font-medium text-accent-primary">
                  Custom
                </span>
              )}
            </div>
            <span className="flex items-center gap-3 text-12">
              <span className="text-tertiary">
                {selected} of {total} selected
              </span>
              <button
                type="button"
                className="font-medium text-accent-primary hover:underline"
                onClick={() => setAll(true)}
              >
                Select all
              </button>
              <button type="button" className="text-secondary hover:underline" onClick={() => setAll(false)}>
                Clear all
              </button>
            </span>
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] text-left">
            <thead>
              <tr className="bg-layer-1/60">
                <th className="px-5 py-3 text-11 font-semibold tracking-wide text-tertiary uppercase">Permission</th>
                <th className="w-44 px-4 py-3">
                  <span
                    className="mx-auto flex w-fit items-center gap-1.5 rounded-full bg-accent-subtle px-2.5 py-1 text-11 font-medium whitespace-nowrap text-accent-primary"
                    title="Work items they created or are assigned to"
                  >
                    <User className="size-3.5" /> Own work items
                  </span>
                </th>
                <th className="w-44 px-4 py-3">
                  <span
                    className="mx-auto flex w-fit items-center gap-1.5 rounded-full bg-success-subtle px-2.5 py-1 text-11 font-medium whitespace-nowrap text-success-primary"
                    title="Everyone else's work items"
                  >
                    <Users className="size-3.5" /> Others&apos; work items
                  </span>
                </th>
              </tr>
            </thead>
            <tbody>
              {simpleRow(SIMPLE_ROWS[0])}
              {simpleRow(SIMPLE_ROWS[1])}
              {PROPERTY_GROUPS.map((group) => {
                const keys = group.properties.map((property) => property.key);
                return (
                  <Fragment key={group.group}>
                    <tr className="border-t border-subtle">
                      <td className="px-5 py-3.5">
                        {rowHeading(ROW_ICONS[group.group], group.label, group.description)}
                      </td>
                      {WHOSE.map((whose) => {
                        const on = keys.filter((key) => permissions.fields[key][whose]).length;
                        return (
                          <td key={whose} className="w-44 px-4 py-3.5">
                            <span className="flex justify-center">
                              <Box
                                checked={on === keys.length}
                                indeterminate={on > 0 && on < keys.length}
                                disabled={readOnly}
                                label={`${group.label} everything, ${whoseLabel(whose)} work items`}
                                onChange={(value) => setGroup(keys, whose, value)}
                              />
                            </span>
                          </td>
                        );
                      })}
                    </tr>
                    {group.properties.map((property) => (
                      <tr key={property.key} className="group/row hover:bg-layer-1/50">
                        <td className="py-0 pr-5 pl-[38px]">
                          <span className="flex h-9 items-center border-l border-subtle pl-[29px] text-13 text-secondary">
                            {property.label}
                          </span>
                        </td>
                        {WHOSE.map((whose) => (
                          <td key={whose} className="w-44 px-4 py-0">
                            <span className="flex h-9 items-center justify-center">
                              <Box
                                checked={permissions.fields[property.key][whose]}
                                disabled={readOnly}
                                label={`${property.label}, ${whoseLabel(whose)} work items`}
                                onChange={(value) => setProperty(property.key, whose, value)}
                              />
                            </span>
                          </td>
                        ))}
                      </tr>
                    ))}
                  </Fragment>
                );
              })}
              {simpleRow(SIMPLE_ROWS[2])}
            </tbody>
          </table>
        </div>
        <p className="border-t border-subtle bg-layer-1/40 px-5 py-2.5 text-11 text-tertiary">
          Own work items are the ones they created or are assigned to; for delete, the ones they created.
        </p>
      </section>

      {/* the teamspace's other switches */}
      <section className="overflow-hidden rounded-xl border border-subtle bg-surface-1">
        <div className="border-b border-subtle px-5 py-3">
          <p className="text-13 font-medium text-primary">Teamspace settings</p>
          <p className="text-12 text-tertiary">Who joins it, intake, and the dashboard.</p>
        </div>
        {(
          [
            {
              key: "is_default",
              label: "Default teamspace",
              hint: "New people join it when they join the workspace.",
            },
            {
              key: "can_decide_intake",
              label: "Decides intake",
              hint: "Its people accept or decline intake work items in the projects this teamspace works on. Admins always can.",
            },
            {
              key: "appear_on_dashboard",
              label: "Appear on dashboard",
              hint: "Show this teamspace on the dashboard.",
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
            <ToggleSwitch
              value={options[option.key]}
              size="sm"
              disabled={readOnly}
              label={option.label}
              onChange={() => setOptions({ ...options, [option.key]: !options[option.key] })}
            />
          </div>
        ))}
      </section>

      {/* only while something changed: floats at the bottom of the window */}
      {!readOnly && dirty && (
        <div className="sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-accent-strong bg-surface-1 px-5 py-3 shadow-raised-200">
          <span className="flex items-center gap-2 text-13 text-primary">
            <span className="size-2 rounded-full bg-accent-primary" />
            You have unsaved changes
          </span>
          <span className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={saving}
              onClick={() => {
                setPermissions(clonePermissions(saved));
                setOptions({
                  is_default: team.is_default,
                  can_decide_intake: team.can_decide_intake,
                  appear_on_dashboard: team.appear_on_dashboard,
                });
              }}
            >
              Discard
            </Button>
            <Button variant="primary" size="sm" loading={saving} onClick={() => void save()}>
              Save changes
            </Button>
          </span>
        </div>
      )}
    </div>
  );
});
