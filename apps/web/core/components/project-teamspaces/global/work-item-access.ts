import type { IGlobalTeam } from "@plane/types";

/** What a teamspace's people may do with work items (admins can always do everything). */
export type TWorkItemAccess = "edit" | "move" | "view";

export const WORK_ITEM_ACCESS_OPTIONS: { key: TWorkItemAccess; label: string; description: string }[] = [
  {
    key: "edit",
    label: "Create and edit",
    description: "Create, edit and move work items, and delete the ones they created (project admins delete any).",
  },
  {
    key: "move",
    label: "Move only",
    description: "Change a work item's state, assignees or order; not create, edit or delete work items.",
  },
  { key: "view", label: "View only", description: "See work items; not create, edit, delete or move them." },
];

export const workItemAccess = (team: Pick<IGlobalTeam, "can_create_work_items" | "can_move_work_items">) =>
  team.can_create_work_items ? "edit" : team.can_move_work_items ? "move" : "view";

export const workItemAccessFlags = (access: TWorkItemAccess) => ({
  can_create_work_items: access === "edit",
  can_move_work_items: access !== "view",
});

export const workItemAccessLabel = (team: Pick<IGlobalTeam, "can_create_work_items" | "can_move_work_items">) =>
  WORK_ITEM_ACCESS_OPTIONS.find((option) => option.key === workItemAccess(team))?.label ?? "";
