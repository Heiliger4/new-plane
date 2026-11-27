import { Fragment, useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { ArrowLeft, ArrowLeftRight, Eye, Info, Pencil, Plus, ShieldCheck, Trash2, User, Users } from "lucide-react";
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

  const simpleRow = (row: (typeof SIMPLE_ROWS)[number]) => {
    const Icon = ROW_ICONS[row.action];
    return (
      <tr key={row.action} className="border-t border-subtle">
        <td className="px-4 py-3">
          <span className="flex items-start gap-3">
            <span className="flex size-8 flex-shrink-0 items-center justify-center rounded-md bg-layer-1">
              <Icon className="size-4 text-secondary" />
            </span>
            <span>
              <span className="block text-13 font-medium text-primary">{row.label}</span>
              <span className="block text-12 text-tertiary">{row.description}</span>
            </span>
          </span>
        </td>
        {WHOSE.map((whose) => ({ whose, key: whose === "own" ? row.own : row.others })).map(({ whose, key }) => (
          <td key={whose} className="px-4 py-3">
            {key ? (
              <Box
                checked={permissions[key]}
                disabled={readOnly || ALWAYS_ON_PERMISSIONS.includes(key)}
                label={`${row.label} ${whose === "own" ? "own" : "others'"} work items`}
                onChange={(value) => setKey(key, value)}
              />
            ) : (
              <span className="text-tertiary">—</span>
            )}
          </td>
        ))}
      </tr>
    );
  };

  return (
    <div className="flex flex-col gap-5 pb-24">
      <Link
        href={`/${workspaceSlug}/settings/teamspaces`}
        className="flex w-fit items-center gap-1 text-12 text-tertiary hover:text-primary"
      >
        <ArrowLeft className="size-3.5" /> Teamspaces
      </Link>
      <div className="flex items-start gap-3">
        <span className="flex size-10 items-center justify-center rounded-lg bg-accent-subtle">
          <ShieldCheck className="size-5 text-accent-primary" />
        </span>
        <div>
          <h2 className="text-18 font-medium text-primary">{team.name} permissions</h2>
          <p className="text-13 text-tertiary">
            What its people can do with the work items they created or are assigned to, and with everyone else&apos;s.
          </p>
        </div>
      </div>
      <p className="flex items-center gap-2 rounded-lg border border-accent-subtle bg-accent-subtle/40 px-3 py-2 text-12 text-secondary">
        <Info className="size-3.5 flex-shrink-0 text-accent-primary" />
        Workspace admins always have full access. Project admins also set dates, the estimate and the priority in their
        projects, and delete any work item when deleting is allowed.
      </p>

      {!readOnly && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-12 text-tertiary">Quick set:</span>
          {WORK_ITEM_PERMISSION_PRESETS.map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => setPermissions(clonePermissions(option.permissions))}
              className={cn("rounded-md border px-2 py-1 text-12", {
                "border-accent-strong bg-accent-subtle text-accent-primary": preset?.key === option.key,
                "border-subtle text-secondary hover:bg-layer-1": preset?.key !== option.key,
              })}
            >
              {option.label}
            </button>
          ))}
          {!preset && (
            <span className="rounded-md border border-accent-strong bg-accent-subtle px-2 py-1 text-12 text-accent-primary">
              Custom
            </span>
          )}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-subtle bg-surface-1">
        <table className="w-full min-w-[560px] text-left">
          <thead>
            <tr className="bg-layer-1">
              <th className="px-4 py-3 text-12 font-medium text-secondary">Permission</th>
              <th className="w-44 px-4 py-3 text-12 font-medium text-secondary">
                <span className="flex items-center gap-1.5" title="Work items they created or are assigned to">
                  <User className="size-3.5" /> Own work items
                </span>
              </th>
              <th className="w-44 px-4 py-3 text-12 font-medium text-secondary">
                <span className="flex items-center gap-1.5" title="Everyone else's work items">
                  <Users className="size-3.5" /> Others&apos; work items
                </span>
              </th>
            </tr>
          </thead>
          <tbody>
            {simpleRow(SIMPLE_ROWS[0])}
            {simpleRow(SIMPLE_ROWS[1])}
            {PROPERTY_GROUPS.map((group) => {
              const Icon = ROW_ICONS[group.group];
              const keys = group.properties.map((property) => property.key);
              return (
                <Fragment key={group.group}>
                  <tr className="border-t border-subtle">
                    <td className="px-4 py-3">
                      <span className="flex items-start gap-3">
                        <span className="flex size-8 flex-shrink-0 items-center justify-center rounded-md bg-layer-1">
                          <Icon className="size-4 text-secondary" />
                        </span>
                        <span>
                          <span className="block text-13 font-medium text-primary">{group.label}</span>
                          <span className="block text-12 text-tertiary">{group.description}</span>
                        </span>
                      </span>
                    </td>
                    {WHOSE.map((whose) => {
                      const on = keys.filter((key) => permissions.fields[key][whose]).length;
                      return (
                        <td key={whose} className="px-4 py-3">
                          <Box
                            checked={on === keys.length}
                            indeterminate={on > 0 && on < keys.length}
                            disabled={readOnly}
                            label={`${group.label} all, ${whose === "own" ? "own" : "others'"} work items`}
                            onChange={(value) => setGroup(keys, whose, value)}
                          />
                        </td>
                      );
                    })}
                  </tr>
                  {group.properties.map((property) => (
                    <tr key={property.key} className="border-t border-subtle/60 bg-layer-1/30">
                      <td className="py-2 pr-4 pl-[60px] text-13 text-secondary">{property.label}</td>
                      {WHOSE.map((whose) => (
                        <td key={whose} className="px-4 py-2">
                          <Box
                            checked={permissions.fields[property.key][whose]}
                            disabled={readOnly}
                            label={`${property.label}, ${whose === "own" ? "own" : "others'"} work items`}
                            onChange={(value) => setProperty(property.key, whose, value)}
                          />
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
      <p className="text-11 text-tertiary">
        Own work items are the ones they created or are assigned to; for delete, the ones they created. Viewing
        can&apos;t be switched off yet.
      </p>

      <div className="rounded-xl border border-subtle bg-surface-1">
        <p className="border-b border-subtle px-4 py-3 text-13 font-medium text-primary">Teamspace</p>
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
            className="flex items-center justify-between gap-4 border-t border-subtle px-4 py-3 first:border-t-0"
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
      </div>

      {!readOnly && (
        <div className="sticky bottom-0 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-subtle bg-surface-1 px-4 py-3 shadow-raised-100">
          <span className="flex items-center gap-3 text-12">
            <span className="text-tertiary">
              {selected} of {total} permissions selected
            </span>
            <button type="button" className="text-accent-primary hover:underline" onClick={() => setAll(true)}>
              Select all
            </button>
            <button type="button" className="text-secondary hover:underline" onClick={() => setAll(false)}>
              Clear all
            </button>
          </span>
          <span className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={!dirty || saving}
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
            <Button variant="primary" size="sm" loading={saving} disabled={!dirty} onClick={() => void save()}>
              Save changes
            </Button>
          </span>
        </div>
      )}
    </div>
  );
});
