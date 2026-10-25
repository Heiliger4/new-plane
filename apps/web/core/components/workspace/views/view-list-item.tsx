import { useRef } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { ViewsIcon } from "@plane/propel/icons";
// components
import { ListItem } from "@/components/core/list";
// hooks
import { useGlobalView } from "@/hooks/store/use-global-view";
import { usePlatformOS } from "@/hooks/use-platform-os";
// local imports
import { WorkspaceViewQuickActions } from "./quick-action";

type Props = { viewId: string };

/** A workspace view in the list, laid out like the project views: icon, name and the ... menu. */
export const GlobalViewListItem = observer(function GlobalViewListItem(props: Props) {
  const { viewId } = props;
  const parentRef = useRef<HTMLDivElement>(null);
  const { workspaceSlug } = useParams();
  const { getViewDetailsById } = useGlobalView();
  const { isMobile } = usePlatformOS();
  const view = getViewDetailsById(viewId);

  if (!view || !workspaceSlug) return null;

  return (
    <ListItem
      prependTitleElement={<ViewsIcon className="h-4 w-4 text-tertiary" />}
      title={view.name}
      itemLink={`/${workspaceSlug}/workspace-views/${view.id}`}
      actionableItems={<WorkspaceViewQuickActions workspaceSlug={workspaceSlug.toString()} view={view} />}
      isMobile={isMobile}
      parentRef={parentRef}
    />
  );
});
