import { API_BASE_URL } from "@plane/constants";
import { generateFileUploadPayload, getFileMetaDataForUpload } from "@plane/services";
import type { TFileSignedURLResponse } from "@plane/types";
import { APIService } from "@/services/api.service";
import { FileUploadService } from "@/services/file-upload.service";

export type TWorkspaceSecurityMember = {
  id: string;
  display_name: string;
  full_name: string;
  email: string;
  avatar: string;
  role: number;
  /** has set up an authenticator app */
  enrolled: boolean;
  /** an admin requires them to sign in with two-factor */
  required: boolean;
};

export type TWorkspaceSecurity = {
  available: boolean;
  you_are_enrolled: boolean;
  your_session_verified: boolean;
  members_total: number;
  members_enrolled: number;
  members_required: number;
  members: TWorkspaceSecurityMember[];
  /** how many members a change affected */
  changed?: number;
};

/** Whom a two-factor change applies to: some members, or everyone */
export type TTwoFactorTargets = { member_ids: string[] } | { all: true };

export type TAnnouncementFormat = "text" | "image";
export type TAnnouncementKind = "info" | "success" | "critical";

/** What the home page shows */
export type TAnnouncementShown = {
  format: TAnnouncementFormat;
  kind: TAnnouncementKind;
  title: string;
  description: string;
  image_url: string | null;
  updated_at: string;
};

/** The saved settings (admins only) */
export type TAnnouncementSettings = TAnnouncementShown & {
  is_enabled: boolean;
  image_asset_id: string | null;
  problems: string[];
};

export type TAnnouncementUpdate = Partial<
  Pick<TAnnouncementSettings, "is_enabled" | "format" | "kind" | "title" | "description" | "image_asset_id">
>;

/** The workspace's sign-in policy (two-factor) and its home page announcement. */
export class WorkspaceSecurityService extends APIService {
  private fileUploadService = new FileUploadService();

  constructor() {
    super(API_BASE_URL);
  }

  private unwrap<T>(request: Promise<{ data: T }>): Promise<T> {
    return request
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  getSecurity(workspaceSlug: string): Promise<TWorkspaceSecurity> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/security/`));
  }

  /** Require (or stop requiring) two-factor sign-in for some members or everyone */
  setTwoFactorRequired(
    workspaceSlug: string,
    targets: TTwoFactorTargets,
    require: boolean
  ): Promise<TWorkspaceSecurity> {
    return this.unwrap(this.patch(`/api/workspaces/${workspaceSlug}/security/`, { ...targets, require }));
  }

  getAnnouncement(
    workspaceSlug: string
  ): Promise<{ shown: TAnnouncementShown | null; settings: TAnnouncementSettings | null }> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/announcement/`));
  }

  updateAnnouncement(workspaceSlug: string, data: TAnnouncementUpdate): Promise<TAnnouncementSettings> {
    return this.unwrap(this.patch(`/api/workspaces/${workspaceSlug}/announcement/`, data));
  }

  /** Hide the announcement for the current user until an admin changes it; send the updated_at that was shown */
  markAnnouncementRead(workspaceSlug: string, updatedAt: string): Promise<{ read_at: string }> {
    return this.unwrap(this.post(`/api/workspaces/${workspaceSlug}/announcement/read/`, { updated_at: updatedAt }));
  }

  /** Upload a banner image; returns its id (to save) and a link to preview it before saving */
  async uploadAnnouncementImage(workspaceSlug: string, file: File): Promise<{ asset_id: string; preview_url: string }> {
    const meta = await getFileMetaDataForUpload(file);
    const created = await this.unwrap<{ asset_id: string; upload_data: TFileSignedURLResponse["upload_data"] }>(
      this.post(`/api/workspaces/${workspaceSlug}/announcement/image/`, meta)
    );
    const payload = generateFileUploadPayload(
      { upload_data: created.upload_data } as unknown as TFileSignedURLResponse,
      file
    );
    await this.fileUploadService.uploadFile(created.upload_data.url, payload);
    return this.unwrap(this.patch(`/api/workspaces/${workspaceSlug}/announcement/image/${created.asset_id}/`, {}));
  }
}

/** Links from the API (images) are relative to the API's address */
export const apiUrl = (path: string | null) => (path ? `${API_BASE_URL}${path}` : null);

export const workspaceSecurityService = new WorkspaceSecurityService();
