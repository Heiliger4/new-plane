import { useState } from "react";
import { RefreshCw } from "lucide-react";
// plane imports
import { IconButton } from "@plane/propel/icon-button";
import { Tooltip } from "@plane/propel/tooltip";
import { cn } from "@plane/utils";
// hooks
import { usePlatformOS } from "@/hooks/use-platform-os";

/** Reloads one section of a page in place (not the whole page); spins while it loads. */
export function RefreshButton(props: { onRefresh: () => Promise<unknown>; className?: string }) {
  const { onRefresh, className } = props;
  const [refreshing, setRefreshing] = useState(false);
  const { isMobile } = usePlatformOS();

  const refresh = async () => {
    if (refreshing) return;
    setRefreshing(true);
    try {
      await onRefresh();
    } catch (error) {
      console.error(error);
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <Tooltip tooltipContent="Refresh" isMobile={isMobile}>
      <IconButton
        variant="secondary"
        size="lg"
        aria-label="Refresh"
        disabled={refreshing}
        onClick={() => void refresh()}
        icon={RefreshCw}
        className={cn({ "[&_svg]:animate-spin": refreshing }, className)}
      />
    </Tooltip>
  );
}
