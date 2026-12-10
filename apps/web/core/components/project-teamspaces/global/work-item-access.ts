import type { IGlobalTeam, TWorkItemPermissionKey, TWorkItemPermissions, TWorkItemProperty } from "@plane/types";

export type TWhose = "own" | "others";
type TGroupRow = {
  action: "create" | "view" | "delete";
  own: TWorkItemPermissionKey;
  others: TWorkItemPermissionKey | null;
};

/** Rows without properties, in the order the permissions page shows them */
export const SIMPLE_ROWS: (TGroupRow & { label: string; description: string })[] = [
  { action: "create", label: "Create", description: "New work items", own: "create", others: null },
  { action: "view", label: "View", description: "Open and read", own: "view_own", others: "view_others" },
  { action: "delete", label: "Delete", description: "Remove for good", own: "delete_own", others: "delete_others" },
];

/** Edit and Move: each a group of work item properties with their own boxes */
export const PROPERTY_GROUPS: {
  group: "edit" | "move";
  label: string;
  description: string;
  properties: { key: TWorkItemProperty; label: string }[];
}[] = [
  {
    group: "edit",
    label: "Edit",
    description: "Change details",
    properties: [
      { key: "title_description", label: "Title & description" },
      { key: "priority", label: "Priority" },
      { key: "start_date", label: "Start date" },
      { key: "target_date", label: "Due date" },
      { key: "estimate", label: "Estimate" },
      { key: "parent", label: "Parent" },
      { key: "labels", label: "Labels" },
    ],
  },
  {
    group: "move",
    label: "Move",
    description: "State, assignees, order",
    properties: [
      { key: "state", label: "State" },
      { key: "assignees", label: "Assignees" },
    ],
  },
];

export const PROPERTY_GROUP: Record<TWorkItemProperty, "edit" | "move"> = Object.fromEntries(
  PROPERTY_GROUPS.flatMap((group) => group.properties.map((property) => [property.key, group.group]))
) as Record<TWorkItemProperty, "edit" | "move">;

/** Viewing can't be switched off yet: hiding work items would need every list, board and search filtered */
export const ALWAYS_ON_PERMISSIONS: TWorkItemPermissionKey[] = ["view_own", "view_others"];

/** Every property follows its group's boxes */
export const fieldsFromGroups = (
  grid: Pick<TWorkItemPermissions, "edit_own" | "edit_others" | "move_own" | "move_others">
): TWorkItemPermissions["fields"] =>
  Object.fromEntries(
    Object.entries(PROPERTY_GROUP).map(([property, group]) => [
      property,
      { own: grid[`${group}_own`], others: grid[`${group}_others`] },
    ])
  ) as TWorkItemPermissions["fields"];

const grid = (...allowed: TWorkItemPermissionKey[]): TWorkItemPermissions => {
  const base = {
    create: allowed.includes("create"),
    view_own: true,
    view_others: true,
    edit_own: allowed.includes("edit_own"),
    edit_others: allowed.includes("edit_others"),
    move_own: allowed.includes("move_own"),
    move_others: allowed.includes("move_others"),
    delete_own: allowed.includes("delete_own"),
    delete_others: allowed.includes("delete_others"),
    import_create: false,
    import_edit_own: false,
    import_edit_others: false,
  };
  return { ...base, fields: fieldsFromGroups(base) };
};

/** One-click presets; the first, third and fourth are the levels teamspaces had before the grid */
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

/**
 * Importing from Excel, off until a teamspace turns it on: new work items (shown under Create; they always go to the
 * Backlog) and updates by ID (shown under Edit; each still needs the boxes of the properties it changes). The presets
 * leave these as they are.
 */
export const IMPORT_KEYS: TWorkItemPermissionKey[] = ["import_create", "import_edit_own", "import_edit_others"];

/** A preset's boxes, keeping the grid's import switches as they are */
export const applyPreset = (current: TWorkItemPermissions, preset: TWorkItemPermissions): TWorkItemPermissions => {
  const next = clonePermissions(preset);
  for (const key of IMPORT_KEYS) next[key] = !!current[key];
  return next;
};

export const clonePermissions = (permissions: TWorkItemPermissions): TWorkItemPermissions => ({
  ...permissions,
  fields: Object.fromEntries(
    Object.entries(permissions.fields).map(([property, boxes]) => [property, { ...boxes }])
  ) as TWorkItemPermissions["fields"],
});

/** A teamspace's old level (two flags) read as a grid, the same way the server reads it */
export const workItemPermissionsFromFlags = (canCreate: boolean, canMove: boolean): TWorkItemPermissions => {
  const key = canCreate ? "full" : canMove ? "move" : "view";
  return clonePermissions(WORK_ITEM_PERMISSION_PRESETS.find((preset) => preset.key === key)!.permissions);
};

type TTeamFlags = Pick<IGlobalTeam, "can_create_work_items" | "can_move_work_items"> & {
  work_item_permissions?: TWorkItemPermissions | null;
};

export const teamWorkItemPermissions = (team: TTeamFlags): TWorkItemPermissions => {
  const saved = team.work_item_permissions;
  if (!saved) return workItemPermissionsFromFlags(team.can_create_work_items, team.can_move_work_items);
  // saved before importing existed: off
  const imports = Object.fromEntries(IMPORT_KEYS.map((key) => [key, !!saved[key]]));
  return { ...saved, ...imports, fields: { ...fieldsFromGroups(saved), ...saved.fields } };
};

const BASE_KEYS: TWorkItemPermissionKey[] = [
  "create",
  "view_own",
  "view_others",
  "edit_own",
  "edit_others",
  "move_own",
  "move_others",
  "delete_own",
  "delete_others",
];

const samePermissions = (a: TWorkItemPermissions, b: TWorkItemPermissions) =>
  BASE_KEYS.every((key) => a[key] === b[key]) &&
  (Object.keys(PROPERTY_GROUP) as TWorkItemProperty[]).every(
    (property) =>
      a.fields[property].own === b.fields[property].own && a.fields[property].others === b.fields[property].others
  );

/** The preset a grid matches (the import switches aside), or null for a custom grid */
export const matchingPreset = (permissions: TWorkItemPermissions) =>
  WORK_ITEM_PERMISSION_PRESETS.find((preset) => samePermissions(preset.permissions, permissions)) ?? null;

/** A short label for a teamspace's work item permissions, e.g. in the teamspaces list */
export const workItemAccessLabel = (team: TTeamFlags) =>
  matchingPreset(teamWorkItemPermissions(team))?.label ?? "Custom";

/** The boxes that can be ticked, and how many are */
export const countPermissions = (permissions: TWorkItemPermissions) => {
  const boxes = [
    permissions.create,
    permissions.view_own,
    permissions.view_others,
    permissions.delete_own,
    permissions.delete_others,
    ...IMPORT_KEYS.map((key) => permissions[key]),
    ...Object.values(permissions.fields).flatMap((property) => [property.own, property.others]),
  ];
  return { selected: boxes.filter(Boolean).length, total: boxes.length };
};

/** The group boxes (edit / move) follow their properties: on when any of them is on */
export const withGroupsFromFields = (permissions: TWorkItemPermissions): TWorkItemPermissions => {
  const next = clonePermissions(permissions);
  for (const { group, properties } of PROPERTY_GROUPS) {
    for (const whose of ["own", "others"] as const) {
      next[`${group}_${whose}`] = properties.some((property) => next.fields[property.key][whose]);
    }
  }
  return next;
};
