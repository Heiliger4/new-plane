import { observer } from "mobx-react";
// plane imports
import { WORKSPACE_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Breadcrumbs } from "@plane/ui";
// components
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { SettingsPageHeader } from "@/components/settings/page-header";
import { WORKSPACE_SETTINGS_ICONS } from "@/components/settings/workspace/sidebar/item-icon";

export const TeamspacesWorkspaceSettingsHeader = observer(function TeamspacesWorkspaceSettingsHeader(props: {
  /** a page under Teamspaces, e.g. a teamspace's Permissions */
  current?: string;
}) {
  const { current } = props;
  const { t } = useTranslation();
  const settingsDetails = WORKSPACE_SETTINGS.teamspaces;
  const Icon = WORKSPACE_SETTINGS_ICONS.teamspaces;

  return (
    <SettingsPageHeader
      leftItem={
        <div className="flex items-center gap-2">
          <Breadcrumbs>
            <Breadcrumbs.Item
              component={
                <BreadcrumbLink
                  label={t(settingsDetails.i18n_label)}
                  icon={<Icon className="size-4 text-tertiary" />}
                />
              }
            />
            {current && <Breadcrumbs.Item component={<BreadcrumbLink label={current} />} />}
          </Breadcrumbs>
        </div>
      }
    />
  );
});
