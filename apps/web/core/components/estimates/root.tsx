import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useEstimateScale } from "@/hooks/use-estimate-scale";
// local imports
import { EstimateLoaderScreen } from "./loader-screen";

type TEstimateRoot = {
  workspaceSlug: string;
  projectId: string;
  isAdmin: boolean;
};

/**
 * A project's estimates follow the workspace estimate scale, so this page only shows it. Workspace admins change
 * it in Settings → Performance → Global settings.
 */
export const EstimateRoot = observer(function EstimateRoot(props: TEstimateRoot) {
  const { workspaceSlug, projectId } = props;
  // hooks
  const { loader, getProjectEstimates } = useProjectEstimates();
  const { scale } = useEstimateScale(workspaceSlug);
  const { t } = useTranslation();

  // loading the project's estimates also puts the project on the workspace scale if it isn't yet
  const { isLoading: isSWRLoading } = useSWR(
    workspaceSlug && projectId ? `PROJECT_ESTIMATES_${workspaceSlug}_${projectId}` : null,
    async () => workspaceSlug && projectId && getProjectEstimates(workspaceSlug, projectId)
  );

  if (loader === "init-loader" || isSWRLoading || !scale) {
    return <EstimateLoaderScreen />;
  }

  const templateTitle = scale.templates.find((item) => item.key === scale.template)?.title ?? "Custom";

  return (
    <div>
      <SettingsHeading
        title={t("project_settings.estimates.heading")}
        description={t("project_settings.estimates.description")}
      />
      <div className="mt-6 space-y-4">
        <div className="rounded-md border border-subtle bg-layer-1 px-4 py-3 text-13 text-secondary">
          Every project uses the workspace estimate scale. Only workspace admins change it
          {scale.is_admin ? (
            <>
              {", in "}
              <Link
                href={`/${workspaceSlug}/settings/performance?tab=global`}
                className="font-medium text-accent-primary hover:underline"
              >
                Performance → Global settings
              </Link>
              .
            </>
          ) : (
            "."
          )}
        </div>
        <p className="text-12 text-tertiary">
          {scale.type === "points" ? "Points" : "Categories"} · {templateTitle}
        </p>
        <div className="overflow-x-auto rounded-md border border-subtle">
          <table className="w-full min-w-[480px] text-13">
            <thead className="bg-layer-1 text-left text-11 tracking-wide text-tertiary uppercase">
              <tr>
                <th className="w-14 px-3 py-2 font-medium">Level</th>
                <th className="px-3 py-2 font-medium">Name</th>
                <th className="px-3 py-2 font-medium">Description</th>
                <th className="w-24 px-3 py-2 font-medium">KPI points</th>
                <th className="w-20 px-3 py-2 font-medium">KPI %</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-subtle">
              {scale.levels.map((level) => (
                <tr key={level.key}>
                  <td className="px-3 py-2 text-tertiary">{level.key}</td>
                  <td className="px-3 py-2 font-medium text-primary">{level.name}</td>
                  <td className="px-3 py-2 text-12 text-secondary">{level.description || "-"}</td>
                  <td className="px-3 py-2 text-secondary">
                    {level.kpi_points} {level.kpi_points === 1 ? "pt" : "pts"}
                  </td>
                  <td className="px-3 py-2 text-secondary">{level.kpi_percentage}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
});
