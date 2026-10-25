import useSWR from "swr";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { ProfileSettingsHeading } from "@/components/settings/profile/heading";
import { EmailSettingsLoader } from "@/components/ui/loader/settings/email";
// services
import { UserService } from "@/services/user.service";
// local imports
import { NotificationsProfileSettingsForm } from "./email-notification-form";
import { TelegramConnectionCard } from "./telegram-connection";

const userService = new UserService();

export const NotificationsProfileSettings = observer(function NotificationsProfileSettings() {
  const { t } = useTranslation();
  // fetching user email notification settings
  const { data, isLoading } = useSWR("CURRENT_USER_EMAIL_NOTIFICATION_SETTINGS", () =>
    userService.currentUserEmailNotificationSettings()
  );

  if (!data || isLoading) {
    return <EmailSettingsLoader />;
  }

  return (
    <div className="size-full">
      <ProfileSettingsHeading
        title={t("account_settings.notifications.heading")}
        description={t("account_settings.notifications.description")}
      />
      <TelegramConnectionCard />
      {data.managed_by_admin && (
        <p className="mt-5 rounded-lg border border-subtle bg-layer-1 px-3 py-2 text-12 text-secondary">
          Your notification settings are managed by your workspace admins. Ask an admin if you&apos;d like them changed.
        </p>
      )}
      <div className="mt-5">
        <NotificationsProfileSettingsForm data={data} editable={!data.managed_by_admin} />
      </div>
    </div>
  );
});
