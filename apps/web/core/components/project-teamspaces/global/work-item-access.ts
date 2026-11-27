import type { IGlobalTeam, TWorkItemPermissionKey, TWorkItemPermissions } from "@plane/types";

/** The boxes of the work item permissions grid, in the order the settings show them */
export const WORK_ITEM_PERMISSION_ROWS: {
  action: "create" | "view" | "edit" | "move" | "delete";
  label: string;
  description: string;
  own: TWorkItemPermissionKey;
  others: TWorkItemPermissionKey | null;
}[] = [
  { action: "create", label: "Create", description: "Create new work items.", own: "create", others: null },
  { action: "view", label: "View", description: "See work items.", own: "view_own", others: "view_others" },
  { action: "edit", label: "Edit", description: "Edit a work item's details.", own: "edit_own", others: "edit_others" },
  {
    action: "move",
    label: "Move",
    description: "Change a work item's state, assignees or order.",
    own: "move_own",
    others: "move_others",
  },
  { action: "delete", label: "Delete", description: "Delete work items.", own: "delete_own", others: "delete_others" },
];

/** Viewing can't be switched off yet: hiding work items would need every list, board and search filtered */
export const ALWAYS_ON_PERMISSIONS: TWorkItemPermissionKey[] = ["view_own", "view_others"];

const grid = (...allowed: TWorkItemPermissionKey[]): TWorkItemPermissions => ({
  create: allowed.includes("create"),
  view_own: true,
  view_others: true,
  edit_own: allowed.includes("edit_own"),
  edit_others: allowed.includes("edit_others"),
  move_own: allowed.includes("move_own"),
  move_others: allowed.includes("move_others"),
  delete_own: allowed.includes("delete_own"),
  delete_others: allowed.includes("delete_others"),
});

/** One-click presets above the grid; the first three are the levels teamspaces had before it */
export const WORK_ITEM_PERMISSION_PRESETS: { key: string; label: string; permissions: TWorkItemPermissions }[] = [
  {
    key: "full",
    label: "Create and edit",
    permissions: grid("create", "edit_own", "edit_others", "move_own", "move_others", "delete_own"),
  },
  {
    key: "no_delete",
    label: "Create and edit, no delete",
    permissions: grid("create", "edit_own", "edit_others", "move_own", "move_others"),
  },
  { key: "move", label: "Move only", permissions: grid("move_own", "move_others") },
  { key: "view", label: "View only", permissions: grid() },
];

/** A teamspace's old level (two flags) read as a grid, the same way the server reads it */
export const workItemPermissionsFromFlags = (canCreate: boolean, canMove: boolean): TWorkItemPermissions => {
  const key = canCreate ? "full" : canMove ? "move" : "view";
  return { ...WORK_ITEM_PERMISSION_PRESETS.find((preset) => preset.key === key)!.permissions };
};

export const teamWorkItemPermissions = (
  team: Pick<IGlobalTeam, "can_create_work_items" | "can_move_work_items"> & {
    work_item_permissions?: TWorkItemPermissions | null;
  }
): TWorkItemPermissions =>
  team.work_item_permissions ?? workItemPermissionsFromFlags(team.can_create_work_items, team.can_move_work_items);

const samePermissions = (a: TWorkItemPermissions, b: TWorkItemPermissions) =>
  (Object.keys(a) as TWorkItemPermissionKey[]).every((key) => a[key] === b[key]);

/** The preset a grid matches, or null for a custom grid */
export const matchingPreset = (permissions: TWorkItemPermissions) =>
  WORK_ITEM_PERMISSION_PRESETS.find((preset) => samePermissions(preset.permissions, permissions)) ?? null;

/** A short label for a teamspace's work item permissions, e.g. in the teamspaces list */
export const workItemAccessLabel = (
  team: Pick<IGlobalTeam, "can_create_work_items" | "can_move_work_items"> & {
    work_item_permissions?: TWorkItemPermissions | null;
  }
) => matchingPreset(teamWorkItemPermissions(team))?.label ?? "Custom";

/** How many boxes of the grid are on (view counts: it's always on) */
export const countPermissions = (permissions: TWorkItemPermissions) =>
  Object.values(permissions).filter(Boolean).length;
