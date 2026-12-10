import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { Avatar } from "@plane/ui";
import { getFileURL } from "@plane/utils";
// components
import { QaImageViewer } from "@/components/qa/image-viewer";
// hooks
import { useMember } from "@/hooks/store/use-member";

/** A person's picture; a click shows it big. */
export const ZoomAvatar = observer(function ZoomAvatar(props: { userId: string }) {
  const { getUserDetails } = useMember();
  const [open, setOpen] = useState<number | null>(null);
  const user = getUserDetails(props.userId);
  const src = getFileURL(user?.avatar_url ?? "") ?? "";
  return (
    <>
      <button
        type="button"
        aria-label={user?.display_name}
        title={user?.display_name}
        disabled={!src}
        onClick={() => setOpen(0)}
        className="flex rounded-full enabled:cursor-zoom-in"
      >
        <Avatar src={src} name={user?.display_name} size="md" />
      </button>
      {src && <QaImageViewer images={[{ src, name: user?.display_name }]} index={open} onChange={setOpen} />}
    </>
  );
});

/** The plan's PMs: the project's Project Managers, read-only here. A picture opens big. */
export const PlanManagers = observer(function PlanManagers(props: {
  workspaceSlug: string;
  projectId: string;
  managerIds: string[];
}) {
  const { workspaceSlug, projectId, managerIds } = props;
  const { getUserDetails } = useMember();
  const [open, setOpen] = useState<number | null>(null);
  const managers = managerIds.map((id) => getUserDetails(id)).filter((u): u is NonNullable<typeof u> => !!u);
  const images = managers.map((m) => ({ src: getFileURL(m.avatar_url ?? "") ?? "", name: m.display_name }));

  if (!managers.length)
    return (
      <Link
        href={`/${workspaceSlug}/settings/projects/${projectId}/members`}
        className="text-tertiary hover:text-secondary hover:underline"
      >
        No PM
      </Link>
    );

  return (
    <span className="flex flex-wrap items-center gap-2">
      PM
      {managers.map((manager, index) => (
        <span key={manager.id} className="flex items-center gap-1">
          <button
            type="button"
            aria-label={`${manager.display_name}'s picture`}
            disabled={!images[index].src}
            onClick={() => setOpen(index)}
            className="rounded-full enabled:cursor-zoom-in"
          >
            <Avatar src={images[index].src} name={manager.display_name} size="md" />
          </button>
          <span className="font-medium text-secondary">{manager.display_name}</span>
        </span>
      ))}
      <QaImageViewer images={images.filter((i) => i.src)} index={open} onChange={setOpen} />
    </span>
  );
});
