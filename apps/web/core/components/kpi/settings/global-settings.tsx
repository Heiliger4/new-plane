import { observer } from "mobx-react";
// local imports
import { KPIEstimateScaleSettings } from "./estimate-scale";

/**
 * Settings → Performance → Global settings: configuration shared by every KPI template.
 * The estimate scale is the first; add further workspace-wide sections here.
 */
export const KPIGlobalSettings = observer(function KPIGlobalSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  return (
    <div className="space-y-5">
      <p className="text-13 text-secondary">Workspace-wide settings shared by every KPI template.</p>
      <KPIEstimateScaleSettings workspaceSlug={workspaceSlug} />
    </div>
  );
});
