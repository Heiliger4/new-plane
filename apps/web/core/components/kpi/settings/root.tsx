import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Loader } from "@plane/ui";
// local imports
import { useKPICatalog } from "../use-kpi-catalog";
import { KPITemplateCatalog } from "./catalog";
import { KPIVersionStudio } from "./studio";

/**
 * Settings → Performance → KPI templates. The front page is only the template and version catalog;
 * everything a template is made of (weights, rules, the estimate scale, standards, formulas, data sources)
 * lives on its detail page.
 */
export const KPITemplateSettings = observer(function KPITemplateSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { catalog, mutate } = useKPICatalog(workspaceSlug);
  const [open, setOpen] = useState<{ templateKey: string; versionId: string } | null>(null);

  if (!catalog)
    return (
      <Loader className="space-y-3">
        <Loader.Item height="160px" />
        <Loader.Item height="240px" />
      </Loader>
    );

  const template = open ? catalog.templates.find((item) => item.key === open.templateKey) : undefined;
  const version = template?.versions.find((item) => item.id === open?.versionId);

  if (template && version)
    return (
      <KPIVersionStudio
        workspaceSlug={workspaceSlug}
        template={template}
        version={version}
        catalog={catalog}
        onBack={() => setOpen(null)}
        onSelectVersion={(versionId) => setOpen({ templateKey: template.key, versionId })}
        onChanged={async (versionId) => {
          await mutate();
          setOpen(versionId ? { templateKey: template.key, versionId } : null);
        }}
      />
    );

  return (
    <KPITemplateCatalog
      workspaceSlug={workspaceSlug}
      catalog={catalog}
      onOpenVersion={(templateKey, versionId) => setOpen({ templateKey, versionId })}
      onRefresh={() => mutate()}
    />
  );
});
