import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { cn } from "@plane/utils";
// components
import { QaIssuesReport, QaTrackersReport } from "@/components/qa/issues-report";
import { QaReport } from "@/components/qa/report";
import { useQaTracker } from "@/components/qa/tracker-context";
import type { Route } from "./+types/page";

const VIEWS = [
  { key: "trackers", label: "All trackers" },
  { key: "issues", label: "Issues" },
  { key: "runs", label: "Test runs", testCases: true },
] as const;

function ProjectQaReportPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  const { tracker } = useQaTracker();
  const [view, setView] = useState<(typeof VIEWS)[number]["key"]>("trackers");
  // every tracker at a glance, the chosen tracker's issues, and for a tracker with test cases its run report
  const views = VIEWS.filter((v) => !("testCases" in v) || tracker?.has_test_cases);
  const current = views.some((v) => v.key === view) ? view : "trackers";
  return (
    <div className="flex flex-col">
      <div className="px-page-x pt-5">
        <div className="inline-flex rounded-md border border-subtle p-0.5" role="tablist" aria-label="Report">
          {views.map((v) => (
            <button
              key={v.key}
              type="button"
              role="tab"
              aria-selected={current === v.key}
              onClick={() => setView(v.key)}
              className={cn(
                "rounded px-3 py-1 text-13",
                current === v.key ? "bg-layer-1 font-medium text-primary" : "text-secondary hover:text-primary"
              )}
            >
              {v.label}
            </button>
          ))}
        </div>
      </div>
      {current === "runs" ? (
        <QaReport workspaceSlug={workspaceSlug} projectId={projectId} />
      ) : (
        <div className="px-page-x py-5">
          {current === "trackers" ? (
            <QaTrackersReport workspaceSlug={workspaceSlug} projectId={projectId} />
          ) : (
            <QaIssuesReport workspaceSlug={workspaceSlug} projectId={projectId} />
          )}
        </div>
      )}
    </div>
  );
}

export default observer(ProjectQaReportPage);
