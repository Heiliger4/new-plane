import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TWorkItemImportAction = "create" | "update" | "unchanged" | "error";

export type TWorkItemImportRow = {
  row: number;
  action: TWorkItemImportAction;
  title: string;
  key: string;
  changes: string[];
  errors: string[];
  warnings: string[];
};

export type TWorkItemImportPreview = {
  rows: TWorkItemImportRow[];
  counts: Record<TWorkItemImportAction, number>;
  columns: string[];
  ignored_columns: string[];
  too_many_rows: boolean;
  max_rows: number;
  /** the Backlog state new work items go to; null when the project has none */
  backlog: string | null;
  can_create: boolean;
  can_update: boolean;
};

export type TWorkItemImportResult = {
  created: { row: number; id: string; key: string }[];
  updated: { row: number; id: string; key: string }[];
  failed: { row: number; error: string }[];
  skipped: number;
  unchanged: number;
};

/** Importing work items from a spreadsheet (`/projects/:projectId/work-items/import/`). */
export class WorkItemImportService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private url(workspaceSlug: string, projectId: string, path = "") {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}/work-items/import/${path}`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** The empty sheet, or (withItems) the project's work items to edit and import again */
  downloadTemplate(workspaceSlug: string, projectId: string, withItems = false): Promise<Blob> {
    return this.unwrap(
      this.get(this.url(workspaceSlug, projectId, "template/"), {
        params: withItems ? { items: 1 } : undefined,
        responseType: "blob",
      })
    );
  }

  preview(workspaceSlug: string, projectId: string, file: File): Promise<TWorkItemImportPreview> {
    const form = new FormData();
    form.append("file", file);
    return this.unwrap(this.post(this.url(workspaceSlug, projectId, "preview/"), form));
  }

  run(workspaceSlug: string, projectId: string, file: File): Promise<TWorkItemImportResult> {
    const form = new FormData();
    form.append("file", file);
    return this.unwrap(this.post(this.url(workspaceSlug, projectId), form));
  }
}

export const workItemImportService = new WorkItemImportService();
