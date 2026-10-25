import useSWR from "swr";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";

export const kpiCatalogKey = (workspaceSlug: string) => `KPI_CATALOG_${workspaceSlug}`;

/** The registered KPI templates with this workspace's versions and the shared scales. */
export const useKPICatalog = (workspaceSlug: string | undefined) => {
  const { data, error, isLoading, mutate } = useSWR(
    workspaceSlug ? kpiCatalogKey(workspaceSlug) : null,
    workspaceSlug ? () => kpiFrameworkService.getCatalog(workspaceSlug) : null,
    { revalidateOnFocus: false }
  );
  return {
    catalog: data,
    error,
    isLoading,
    mutate,
    getTemplate: (key: string | null | undefined) => data?.templates.find((template) => template.key === key),
  };
};
