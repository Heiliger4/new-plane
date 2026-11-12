import type { AxiosRequestConfig } from "axios";
// plane imports
import { API_BASE_URL } from "@plane/constants";
import { generateFileUploadPayload, getFileMetaDataForUpload } from "@plane/services";
import type { TFileSignedURLResponse } from "@plane/types";
// services
import { APIService } from "@/services/api.service";
import { FileUploadService } from "@/services/file-upload.service";

/** A document attached to a page (its Documents tab). */
export type TPageDocument = {
  id: string;
  attributes: { name: string; type: string; size: number };
  /** where it downloads from (an API path) */
  asset_url: string;
  page: string;
  project: string;
  size: number;
  created_by: string;
  created_at: string;
  updated_at: string;
};

type TPageDocumentUploadResponse = TFileSignedURLResponse & { attachment: TPageDocument };

/** Upload, list and remove the documents attached to a project page. */
export class ProjectPageDocumentService extends APIService {
  private fileUploadService: FileUploadService;

  constructor() {
    super(API_BASE_URL);
    this.fileUploadService = new FileUploadService();
  }

  private url(workspaceSlug: string, projectId: string, pageId: string, documentId?: string) {
    const base = `/api/workspaces/${workspaceSlug}/projects/${projectId}/pages/${pageId}/documents/`;
    return documentId ? `${base}${documentId}/` : base;
  }

  async list(workspaceSlug: string, projectId: string, pageId: string): Promise<TPageDocument[]> {
    return this.get(this.url(workspaceSlug, projectId, pageId))
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Starts the upload, sends the file straight to storage, then marks it uploaded. */
  async upload(
    workspaceSlug: string,
    projectId: string,
    pageId: string,
    file: File,
    onUploadProgress?: AxiosRequestConfig["onUploadProgress"]
  ): Promise<TPageDocument> {
    try {
      const fileMetaData = await getFileMetaDataForUpload(file);
      const started: TPageDocumentUploadResponse = (
        await this.post(this.url(workspaceSlug, projectId, pageId), fileMetaData)
      ).data;
      await this.fileUploadService.uploadFile(
        started.upload_data.url,
        generateFileUploadPayload(started, file),
        onUploadProgress
      );
      return (await this.patch(this.url(workspaceSlug, projectId, pageId, started.asset_id))).data;
    } catch (error) {
      throw (error as { response?: { data?: unknown } })?.response?.data ?? error;
    }
  }

  async remove(workspaceSlug: string, projectId: string, pageId: string, documentId: string): Promise<void> {
    return this.delete(this.url(workspaceSlug, projectId, pageId, documentId))
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
