import { API_BASE_URL } from "@plane/constants";
import type { IEstimateScale, TEstimateScaleFormData } from "@plane/types";
import { APIService } from "@/services/api.service";

/** Client for the workspace estimate scale every project follows. Only workspace admins change it. */
export class EstimateScaleService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private url(workspaceSlug: string) {
    return `/api/workspaces/${workspaceSlug}/estimate-scale/`;
  }

  private async unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  getScale(workspaceSlug: string): Promise<IEstimateScale> {
    return this.unwrap(this.get(this.url(workspaceSlug)));
  }

  updateScale(workspaceSlug: string, data: TEstimateScaleFormData): Promise<IEstimateScale> {
    return this.unwrap(this.put(this.url(workspaceSlug), data));
  }

  /** New KPI points for the six levels, for work starting on or after `effectiveFrom` (YYYY-MM-DD) */
  setPoints(workspaceSlug: string, effectiveFrom: string, points: number[]): Promise<IEstimateScale> {
    return this.unwrap(this.post(`${this.url(workspaceSlug)}points/`, { effective_from: effectiveFrom, points }));
  }

  cancelPoints(workspaceSlug: string, effectiveFrom: string): Promise<IEstimateScale> {
    return this.unwrap(
      this.delete(`${this.url(workspaceSlug)}points/`, undefined, { params: { effective_from: effectiveFrom } })
    );
  }
}

export const estimateScaleService = new EstimateScaleService();
