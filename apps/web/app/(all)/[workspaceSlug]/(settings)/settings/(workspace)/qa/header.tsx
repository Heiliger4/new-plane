import { observer } from "mobx-react";
// plane imports
import { WORKSPACE_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Breadcrumbs } from "@plane/ui";
// components
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { SettingsPageHeader } from "@/components/settings/page-header";
import { WORKSPACE_SETTINGS_ICONS } from "@/components/settings/workspace/sidebar/item-icon";

/** The breadcrumbs: Issue tracker, then the tracker when one is open. */
export const QaWorkspaceSettingsHeader = observer(function QaWorkspaceSettingsHeader(props: {
  workspaceSlug?: string;
  trackerName?: string;
}) {
  const { workspaceSlug, trackerName } = props;
  const { t } = useTranslation();
  const settingsDetails = WORKSPACE_SETTINGS["qa"];
  const Icon = WORKSPACE_SETTINGS_ICONS["qa"];

  return (
    <SettingsPageHeader
      leftItem={
        <div className="flex items-center gap-2">
          <Breadcrumbs>
            <Breadcrumbs.Item
              component={
                <BreadcrumbLink
                  label={t(settingsDetails.i18n_label)}
                  href={trackerName && workspaceSlug ? `/${workspaceSlug}/settings/qa` : undefined}
                  icon={<Icon className="size-4 text-tertiary" />}
                />
              }
            />
            {trackerName && <Breadcrumbs.Item component={<BreadcrumbLink label={trackerName} isLast />} isLast />}
          </Breadcrumbs>
        </div>
      }
    />
  );
});
