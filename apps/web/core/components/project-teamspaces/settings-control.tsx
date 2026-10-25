import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import { AlertModalCore, ToggleSwitch } from "@plane/ui";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
// hooks
import { useProject } from "@/hooks/store/use-project";

type Props = { workspaceSlug: string; projectId: string; disabled?: boolean };

/**
 * Teamspaces toggle. Turning it on is confirmed first because it is one way: the API refuses
 * to turn it off again, so once on the switch stays on and disabled.
 */
export const ProjectTeamspacesSettingsControl = observer(function ProjectTeamspacesSettingsControl(props: Props) {
  const { workspaceSlug, projectId, disabled = false } = props;
  const { t } = useTranslation();
  const { getProjectById, updateProject } = useProject();
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const isEnabled = !!getProjectById(projectId)?.teamspace_view;

  const handleEnable = async () => {
    setIsSubmitting(true);
    try {
      await updateProject(workspaceSlug, projectId, { teamspace_view: true });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Success!", message: "Teamspaces are turned on for this project." });
      setIsConfirmOpen(false);
    } catch {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Error!",
        message: "Teamspaces could not be turned on. Please try again.",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <SettingsBoxedControlItem
        title={t("project_settings.features.teamspaces.toggle_title")}
        description={t("project_settings.features.teamspaces.toggle_description")}
        control={
          <Tooltip tooltipContent="Teamspaces can't be turned off once they are on." disabled={!isEnabled}>
            <span>
              <ToggleSwitch
                value={isEnabled}
                onChange={() => !isEnabled && setIsConfirmOpen(true)}
                disabled={disabled || isEnabled}
                size="sm"
              />
            </span>
          </Tooltip>
        }
      />
      <AlertModalCore
        variant="primary"
        isOpen={isConfirmOpen}
        handleClose={() => !isSubmitting && setIsConfirmOpen(false)}
        handleSubmit={() => void handleEnable()}
        isSubmitting={isSubmitting}
        title={t("project_settings.features.teamspaces.confirm_title")}
        content={t("project_settings.features.teamspaces.confirm_description")}
        primaryButtonText={{ loading: "Turning on", default: "Turn on" }}
        secondaryButtonText="Cancel"
      />
    </>
  );
});
