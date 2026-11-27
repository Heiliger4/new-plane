import { useId } from "react";
import { ArrowLeftRight, Eye, Info, Pencil, Plus, Trash2, User, Users } from "lucide-react";
import type { TWorkItemPermissionKey, TWorkItemPermissions } from "@plane/types";
import { Checkbox } from "@plane/ui";
import { cn } from "@plane/utils";
// local
import {
  ALWAYS_ON_PERMISSIONS,
  WORK_ITEM_PERMISSION_PRESETS,
  WORK_ITEM_PERMISSION_ROWS,
  countPermissions,
  matchingPreset,
} from "./work-item-access";

const ROW_ICONS = { create: Plus, view: Eye, edit: Pencil, move: ArrowLeftRight, delete: Trash2 };
const TOTAL = WORK_ITEM_PERMISSION_ROWS.reduce((total, row) => total + (row.others ? 2 : 1), 0);

type Props = {
  value: TWorkItemPermissions;
  /** omitted: read only (e.g. on the profile page) */
  onChange?: (value: TWorkItemPermissions) => void;
};

/** What a teamspace's people may do with their own work items and with others', as a grid of boxes. */
export function WorkItemPermissionsGrid(props: Props) {
  const { value, onChange } = props;
  const readOnly = !onChange;
  const idPrefix = useId();
  const preset = matchingPreset(value);

  const set = (key: TWorkItemPermissionKey, allowed: boolean) => onChange?.({ ...value, [key]: allowed });
  const setAll = (allowed: boolean) => {
    const next = { ...value };
    for (const row of WORK_ITEM_PERMISSION_ROWS) {
      next[row.own] = allowed || ALWAYS_ON_PERMISSIONS.includes(row.own);
      if (row.others) next[row.others] = allowed || ALWAYS_ON_PERMISSIONS.includes(row.others);
    }
    onChange?.(next);
  };

  const cell = (key: TWorkItemPermissionKey | null, tone: "own" | "others") => {
    if (!key) return <span className="text-tertiary">—</span>;
    const locked = ALWAYS_ON_PERMISSIONS.includes(key);
    return (
      <label
        htmlFor={`${idPrefix}-${key}`}
        className={cn("flex items-center gap-2 text-13 text-secondary", {
          "cursor-pointer": !readOnly && !locked,
        })}
        title={locked ? "Viewing can't be switched off yet." : undefined}
      >
        <Checkbox
          id={`${idPrefix}-${key}`}
          checked={value[key]}
          disabled={readOnly || locked}
          onChange={(event) => set(key, event.target.checked)}
          aria-label={`${key.replace("_", " ")} (${tone === "own" ? "own work items" : "others' work items"})`}
        />
        Allow
      </label>
    );
  };

  return (
    <div className="space-y-2">
      {!readOnly && (
        <div className="flex flex-wrap gap-1.5">
          {WORK_ITEM_PERMISSION_PRESETS.map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => onChange?.({ ...option.permissions })}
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
      <div className="overflow-x-auto rounded-lg border border-subtle">
        <table className="w-full min-w-[440px] text-left">
          <thead>
            <tr className="border-b border-subtle bg-layer-1">
              <th className="px-3 py-2 text-12 font-medium text-secondary">Permission</th>
              <th className="px-3 py-2 text-12 font-medium text-secondary">
                <span className="flex items-center gap-1.5" title="Work items they created or are assigned to">
                  <User className="size-3.5" /> Own work items
                </span>
              </th>
              <th className="px-3 py-2 text-12 font-medium text-secondary">
                <span className="flex items-center gap-1.5" title="Everyone else's work items">
                  <Users className="size-3.5" /> Others' work items
                </span>
              </th>
            </tr>
          </thead>
          <tbody>
            {WORK_ITEM_PERMISSION_ROWS.map((row) => {
              const Icon = ROW_ICONS[row.action];
              return (
                <tr key={row.action} className="border-b border-subtle last:border-b-0">
                  <td className="px-3 py-2">
                    <span className="flex items-start gap-2">
                      <Icon className="mt-0.5 size-3.5 flex-shrink-0 text-tertiary" />
                      <span>
                        <span className="block text-13 font-medium text-primary">{row.label}</span>
                        <span className="block text-11 text-tertiary">{row.description}</span>
                      </span>
                    </span>
                  </td>
                  <td className="px-3 py-2">{cell(row.own, "own")}</td>
                  <td className="px-3 py-2">{cell(row.others, "others")}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="flex items-start gap-1.5 text-11 text-tertiary">
        <Info className="mt-px size-3 flex-shrink-0" />
        Own work items are the ones they created or are assigned to; for delete, the ones they created. Project admins
        delete any work item when deleting is allowed.
      </p>
      {!readOnly && (
        <div className="flex items-center gap-3 text-12">
          <span className="text-tertiary">
            {countPermissions(value)} of {TOTAL} permissions selected
          </span>
          <button type="button" className="text-accent-primary hover:underline" onClick={() => setAll(true)}>
            Select all
          </button>
          <button type="button" className="text-secondary hover:underline" onClick={() => setAll(false)}>
            Clear all
          </button>
        </div>
      )}
    </div>
  );
}
