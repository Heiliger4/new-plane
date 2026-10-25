import { useEffect } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { IUserEmailNotificationSettings } from "@plane/types";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { ToggleSwitch } from "@plane/ui";
// components
import { SettingsControlItem } from "@/components/settings/control-item";
import { UserService } from "@/services/user.service";

type Props = {
  data: IUserEmailNotificationSettings;
  /** workspace admins change their own settings; members' are managed by admins */
  editable: boolean;
};

const userService = new UserService();

export const NotificationsProfileSettingsForm = observer(function NotificationsProfileSettingsForm(props: Props) {
  const { data, editable } = props;
  // translation
  const { t } = useTranslation();
  // form data
  const { control, reset } = useForm<IUserEmailNotificationSettings>({
    defaultValues: {
      ...data,
    },
  });

  useEffect(() => {
    reset(data);
  }, [reset, data]);

  const save = async (
    key: keyof IUserEmailNotificationSettings,
    value: boolean,
    onChange: (value: boolean) => void
  ) => {
    onChange(value);
    try {
      await userService.updateCurrentUserEmailNotificationSettings({ [key]: value });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Saved", message: "Your notification settings were updated." });
    } catch {
      onChange(!value);
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not saved",
        message: "Your notification settings could not be updated.",
      });
    }
  };

  return (
    <div className="flex flex-col gap-y-1">
      <SettingsControlItem
        title={t("property_changes")}
        description={t("property_changes_description")}
        control={
          <Controller
            control={control}
            name="property_change"
            render={({ field: { value, onChange } }) => (
              <ToggleSwitch
                value={value}
                onChange={() => void save("property_change", !value, onChange)}
                disabled={!editable}
                size="sm"
              />
            )}
          />
        }
      />
      <SettingsControlItem
        title={t("state_change")}
        description={t("state_change_description")}
        control={
          <Controller
            control={control}
            name="state_change"
            render={({ field: { value, onChange } }) => (
              <ToggleSwitch
                value={value}
                onChange={() => void save("state_change", !value, onChange)}
                disabled={!editable}
                size="sm"
              />
            )}
          />
        }
      />
      <div className="border-l-3 border-subtle-1 pl-3">
        <SettingsControlItem
          title={t("issue_completed")}
          description={t("issue_completed_description")}
          control={
            <Controller
              control={control}
              name="issue_completed"
              render={({ field: { value, onChange } }) => (
                <ToggleSwitch
                  value={value}
                  onChange={() => void save("issue_completed", !value, onChange)}
                  disabled={!editable}
                  size="sm"
                />
              )}
            />
          }
        />
      </div>
      <SettingsControlItem
        title={t("comments")}
        description={t("comments_description")}
        control={
          <Controller
            control={control}
            name="comment"
            render={({ field: { value, onChange } }) => (
              <ToggleSwitch
                value={value}
                onChange={() => void save("comment", !value, onChange)}
                disabled={!editable}
                size="sm"
              />
            )}
          />
        }
      />
      <SettingsControlItem
        title={t("mentions")}
        description={t("mentions_description")}
        control={
          <Controller
            control={control}
            name="mention"
            render={({ field: { value, onChange } }) => (
              <ToggleSwitch
                value={value}
                onChange={() => void save("mention", !value, onChange)}
                disabled={!editable}
                size="sm"
              />
            )}
          />
        }
      />
    </div>
  );
});
