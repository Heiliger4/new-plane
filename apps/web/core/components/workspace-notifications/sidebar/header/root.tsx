import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { InboxIcon } from "@plane/propel/icons";
import { Breadcrumbs, Header } from "@plane/ui";
// components
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { useAppRouter } from "@/hooks/use-app-router";
import { describeReturnPath, inboxReturnPath } from "@/hooks/use-inbox-return";
// local imports
import { NotificationSidebarHeaderOptions } from "./options";

type TNotificationSidebarHeader = {
  workspaceSlug: string;
};

export const NotificationSidebarHeader = observer(function NotificationSidebarHeader(
  props: TNotificationSidebarHeader
) {
  const { workspaceSlug } = props;
  const { t } = useTranslation();
  const router = useAppRouter();
  // back to the page the inbox was opened from (read after mounting: it lives in this tab's storage)
  const [backTo, setBackTo] = useState(`/${workspaceSlug}/`);
  useEffect(() => setBackTo(inboxReturnPath(workspaceSlug)), [workspaceSlug]);

  // Esc closes the inbox, unless typing or a dialog is open
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, [contenteditable=true], [role=dialog], [role=menu]")) return;
      if (document.querySelector("[role=dialog]")) return;
      router.push(backTo);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [backTo, router]);

  if (!workspaceSlug) return <></>;
  return (
    <Header className="my-auto bg-surface-1">
      <Header.LeftItem>
        <Link
          href={backTo}
          className="mr-1 flex items-center gap-1 rounded-md px-1.5 py-1 text-12 text-secondary hover:bg-layer-1-hover hover:text-primary"
          title="Back (Esc)"
        >
          <ArrowLeft className="size-3.5" />
          <span className="max-w-28 truncate">{describeReturnPath(backTo, workspaceSlug)}</span>
        </Link>
        <Breadcrumbs>
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label={t("notification.label")}
                icon={<InboxIcon className="h-4 w-4 text-primary" />}
                disableTooltip
              />
            }
          />
        </Breadcrumbs>
      </Header.LeftItem>
      <Header.RightItem>
        <NotificationSidebarHeaderOptions workspaceSlug={workspaceSlug} />
      </Header.RightItem>
    </Header>
  );
});
