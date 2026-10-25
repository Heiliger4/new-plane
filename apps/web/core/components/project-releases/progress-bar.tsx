import { STATE_GROUPS } from "@plane/constants";
import type { TProjectReleaseProgress } from "@plane/types";

/** Completed / pending / cancelled bar for a release scope. */
export function ReleaseProgressBar(props: { progress: TProjectReleaseProgress; showLabel?: boolean }) {
  const { progress, showLabel = true } = props;
  const total = Math.max(progress.total_issues, 1);
  const segments = [
    { key: "completed", count: progress.completed_issues, color: STATE_GROUPS.completed.color, label: "Completed" },
    { key: "pending", count: progress.pending_issues, color: STATE_GROUPS.started.color, label: "Pending" },
    { key: "cancelled", count: progress.cancelled_issues, color: STATE_GROUPS.cancelled.color, label: "Cancelled" },
  ];

  return (
    <div className="w-full space-y-1">
      {showLabel && (
        <div className="flex items-center justify-between text-12">
          <span className="text-secondary">
            {progress.completed_issues}/{progress.total_issues} completed
          </span>
          <span className="font-medium text-primary">{progress.progress}%</span>
        </div>
      )}
      <div
        className="flex h-2 w-full overflow-hidden rounded-full bg-layer-1"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress.progress}
      >
        {segments.map((segment) =>
          segment.count ? (
            <div
              key={segment.key}
              title={`${segment.label}: ${segment.count}`}
              style={{ width: `${(segment.count / total) * 100}%`, backgroundColor: segment.color }}
            />
          ) : null
        )}
      </div>
    </div>
  );
}
