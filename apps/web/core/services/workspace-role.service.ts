import { API_BASE_URL } from "@plane/constants";
import type {
  IWorkspaceRole,
  IWorkspaceRolesResponse,
  TWorkItemPermissions,
  TWorkspaceRoleFormData,
} from "@plane/types";
import { APIService } from "@/services/api.service";

/** Workspace roles (built-in and custom), their feature permissions and member assignments. */
export class WorkspaceRoleService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private url(workspaceSlug: string) {
    return `/api/workspaces/${workspaceSlug}/roles`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** feature permission keys the current user's role grants */
  getMyPermissions(workspaceSlug: string): Promise<{
    permissions: string[];
    can_create_work_items?: boolean;
    can_move_work_items?: boolean;
    work_item_permissions?: TWorkItemPermissions;
    intake_project_ids?: string[];
    can_create_projects?: boolean;
    can_create_workspaces?: boolean;
  }> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/permissions/me/`));
  }

  list(workspaceSlug: string): Promise<IWorkspaceRolesResponse> {
    return this.unwrap(this.get(`${this.url(workspaceSlug)}/`));
  }

  create(workspaceSlug: string, data: TWorkspaceRoleFormData): Promise<IWorkspaceRole> {
    return this.unwrap(this.post(`${this.url(workspaceSlug)}/`, data));
  }

  update(workspaceSlug: string, roleId: string, data: Partial<TWorkspaceRoleFormData>): Promise<IWorkspaceRole> {
    return this.unwrap(this.patch(`${this.url(workspaceSlug)}/${roleId}/`, data));
  }

  remove(workspaceSlug: string, roleId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.url(workspaceSlug)}/${roleId}/`));
  }

  assign(
    workspaceSlug: string,
    memberId: string,
    roleId: string
  ): Promise<{ member_id: string; role_id: string; base_role: number }> {
    return this.unwrap(this.put(`${this.url(workspaceSlug)}/members/${memberId}/`, { role_id: roleId }));
  }
}

export const workspaceRoleService = new WorkspaceRoleService();
