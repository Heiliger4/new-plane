/** The built-in access level a role inherits: Admin 20, Member 15, Guest 5 */
export type TWorkspaceBaseRole = 20 | 15 | 5;

export interface IFeaturePermission {
  key: string;
  label: string;
  description: string;
  group: string;
  /** roles based on Guest may only hold permissions that allow it */
  allow_guest: boolean;
  /** when set, only the built-in role with this key holds it (e.g. "ceo" for the AI assistant) */
  exclusive_to: string | null;
  /** held only by the roles it is ticked for, Admin-based roles included */
  explicit?: boolean;
}

export interface IWorkspaceRole {
  id: string;
  key: string;
  name: string;
  description: string;
  base_role: TWorkspaceBaseRole;
  base_role_label: string;
  permissions: string[];
  is_system: boolean;
  /** the built-in Admin role: always every permission */
  is_locked: boolean;
  /** everything except Admin, Member and Guest can be deleted */
  is_deletable: boolean;
  member_count: number;
}

export interface IWorkspaceRolesResponse {
  roles: IWorkspaceRole[];
  permissions: IFeaturePermission[];
  /** member user id -> role id */
  assignments: Record<string, string>;
  can_manage: boolean;
}

export type TWorkspaceRoleFormData = {
  name: string;
  description?: string;
  base_role: TWorkspaceBaseRole;
  permissions: string[];
};
