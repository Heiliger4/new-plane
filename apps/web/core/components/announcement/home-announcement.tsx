import useSWR from "swr";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
// services
import { apiUrl, workspaceSecurityService } from "@/services/workspace-security.service";
// local imports
import { AnnouncementBanner } from "./banner";

type TAnnouncement = Awaited<ReturnType<typeof workspaceSecurityService.getAnnouncement>>;

/** The same response with nothing shown */
const hidden = (current: TAnnouncement | undefined): TAnnouncement => ({
  settings: current?.settings ?? null,
  shown: null,
});

export const announcementKey = (workspaceSlug: string) => `WORKSPACE_ANNOUNCEMENT_${workspaceSlug}`;

/**
 * The workspace announcement at the top of the home page; nothing when it is off, incomplete, can't be loaded or the
 * person already marked this version as read (an admin's change shows it again).
 */
export function HomeAnnouncement(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, mutate } = useSWR(
    announcementKey(workspaceSlug),
    () => workspaceSecurityService.getAnnouncement(workspaceSlug),
    {
      revalidateOnFocus: false,
    }
  );
  const shown = data?.shown;
  if (!shown) return null;

  // hidden at once; back again with a toast if the server couldn't save it
  const handleRead = async () => {
    try {
      await mutate(
        async (current) => {
          await workspaceSecurityService.markAnnouncementRead(workspaceSlug, shown.updated_at);
          return hidden(current);
        },
        { optimisticData: hidden, rollbackOnError: true, revalidate: false }
      );
    } catch {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Couldn't mark it as read",
        message: "The announcement is back. Try again in a moment.",
      });
    }
  };

  return (
    <AnnouncementBanner
      format={shown.format}
      kind={shown.kind}
      title={shown.title}
      description={shown.description}
      imageUrl={apiUrl(shown.image_url)}
      onRead={() => void handleRead()}
      className="mt-6"
    />
  );
}
