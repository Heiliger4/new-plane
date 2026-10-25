import { PROJECT_RELEASE_STATUS_MAP } from "@plane/constants";
import type { TReleaseStatus } from "@plane/types";
import { cn } from "@plane/utils";

export function ReleaseStatusBadge(props: { status: TReleaseStatus; className?: string }) {
  const { status, className } = props;
  const details = PROJECT_RELEASE_STATUS_MAP[status];
  return (
    <span
      className={cn(
        "inline-flex flex-shrink-0 items-center rounded-md px-2 py-0.5 text-11 font-medium",
        details?.className,
        className
      )}
    >
      {details?.label ?? status}
    </span>
  );
}
