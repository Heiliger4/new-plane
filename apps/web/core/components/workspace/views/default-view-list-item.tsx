import { useRef } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { useTranslation } from "@plane/i18n";
import { ViewsIcon } from "@plane/propel/icons";
import type { TStaticViewTypes } from "@plane/types";
// components
import { ListItem } from "@/components/core/list";
// hooks
import { usePlatformOS } from "@/hooks/use-platform-os";
// local imports
import { DefaultWorkspaceViewQuickActions } from "./default-view-quick-action";

type Props = { view: { key: TStaticViewTypes; i18n_label: string } };

/** A built-in view (All work items) in the list; it can be opened or shared, not edited or deleted. */
export const GlobalDefaultViewListItem = observer(function GlobalDefaultViewListItem(props: Props) {
  const { view } = props;
  const parentRef = useRef<HTMLDivElement>(null);
  const { workspaceSlug } = useParams();
  const { t } = useTranslation();
  const { isMobile } = usePlatformOS();

  if (!workspaceSlug) return null;

  return (
    <ListItem
      prependTitleElement={<ViewsIcon className="h-4 w-4 text-tertiary" />}
      title={t(view.i18n_label)}
      itemLink={`/${workspaceSlug}/workspace-views/${view.key}`}
      actionableItems={<DefaultWorkspaceViewQuickActions workspaceSlug={workspaceSlug.toString()} view={view} />}
      isMobile={isMobile}
      parentRef={parentRef}
    />
  );
});
