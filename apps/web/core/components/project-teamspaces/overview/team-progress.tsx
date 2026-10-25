import { useState } from "react";
import { AlertTriangle, CalendarClock } from "lucide-react";
// plane imports
import { ISSUE_PRIORITIES } from "@plane/constants";
import type { TProjectTeamChartBar, TProjectTeamProgress } from "@plane/types";
import { CustomSelect } from "@plane/ui";
import { renderFormattedDate } from "@plane/utils";

type TChartDimension = "due_date" | "start_date" | "priority";

const DIMENSION_LABELS: Record<TChartDimension, string> = {
  due_date: "Due date",
  start_date: "Start date",
  priority: "Priority",
};

const COMPLETED_COLOR = "#0055ff";
const PENDING_COLOR = "rgba(128, 128, 128, 0.25)";

type Props = { progress: TProjectTeamProgress };

const barLabel = (dimension: TChartDimension, bar: TProjectTeamChartBar) => {
  if (dimension === "priority") return ISSUE_PRIORITIES.find((priority) => priority.key === bar.key)?.title ?? bar.key;
  return renderFormattedDate(bar.key, "MMM dd") ?? bar.key;
};

/** Overdue banner, completed vs pending bars and the summary of team work item states. */
export function TeamspaceTeamProgress(props: Props) {
  const { progress } = props;
  const [dimension, setDimension] = useState<TChartDimension>("due_date");
  const bars = progress.chart[dimension];
  const max = Math.max(1, ...bars.map((bar) => bar.pending + bar.completed));
  const pending = progress.by_state_group.unstarted + progress.by_state_group.started;
  const missingDates = dimension === "start_date" ? progress.no_start_date_work_items : progress.no_due_date_work_items;

  return (
    <div className="space-y-5">
      {progress.overdue_work_items > 0 && (
        <div className="flex items-center gap-2 rounded-md border border-danger-subtle bg-danger-subtle px-4 py-3 text-13 text-danger-primary">
          <CalendarClock className="h-4 w-4 flex-shrink-0" />
          {progress.overdue_work_items} work item{progress.overdue_work_items === 1 ? " is" : "s are"} overdue
        </div>
      )}
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        <div>
          <div className="mb-4 flex flex-wrap items-center gap-2 text-13 text-secondary">
            Progress on <span className="font-medium text-primary">Work items</span> view by
            <CustomSelect
              value={dimension}
              label={DIMENSION_LABELS[dimension]}
              onChange={(value: TChartDimension) => setDimension(value)}
              buttonClassName="border border-subtle rounded-md px-2 py-0.5 text-primary"
              input
            >
              {(Object.keys(DIMENSION_LABELS) as TChartDimension[]).map((key) => (
                <CustomSelect.Option key={key} value={key}>
                  {DIMENSION_LABELS[key]}
                </CustomSelect.Option>
              ))}
            </CustomSelect>
          </div>
          {bars.every((bar) => bar.pending + bar.completed === 0) ? (
            <p className="py-16 text-center text-13 text-tertiary">No team work items to chart yet.</p>
          ) : (
            <div className="flex gap-2">
              <div className="flex h-64 flex-col justify-between pb-5 text-right text-11 text-tertiary">
                <span>{max}</span>
                <span>{Math.round(max / 2)}</span>
                <span>0</span>
              </div>
              <div className="flex h-64 flex-1 items-end gap-3 border-l border-subtle px-3">
                {bars.map((bar) => {
                  const total = bar.pending + bar.completed;
                  const percent = total ? Math.round((bar.completed / total) * 100) : 0;
                  return (
                    <div key={bar.key} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1">
                      <div
                        className="flex w-full max-w-14 flex-col justify-end overflow-hidden rounded-t-sm"
                        style={{ height: `calc(${(total / max) * 100}% - 20px)`, backgroundColor: PENDING_COLOR }}
                        title={`${bar.completed} completed · ${bar.pending} pending`}
                      >
                        <div
                          className="flex w-full items-end justify-center pb-1 text-11 font-medium text-on-color"
                          style={{
                            height: `${percent}%`,
                            backgroundColor: COMPLETED_COLOR,
                            minHeight: bar.completed ? 18 : 0,
                          }}
                        >
                          {bar.completed > 0 && `${percent}%`}
                        </div>
                      </div>
                      {bar.completed === 0 && <span className="text-11 text-tertiary">0%</span>}
                      <span className="h-4 truncate text-11 text-tertiary">{barLabel(dimension, bar)}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
        <div className="text-13">
          <h4 className="mb-3 font-medium text-primary">Summary of teamspace&apos;s work items</h4>
          {dimension !== "priority" && missingDates > 0 && (
            <p className="mb-3 flex items-start gap-2 text-warning-primary">
              <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
              {missingDates} work item{missingDates === 1 ? " is" : "s are"} not assigned{" "}
              {dimension === "start_date" ? "a start" : "a due"} date
            </p>
          )}
          <dl className="divide-y divide-subtle border-y border-subtle">
            <div className="flex justify-between py-2 text-secondary">
              <dt>States on chart</dt>
              <dd>Work items</dd>
            </div>
            <div className="flex justify-between py-2">
              <dt className="flex items-center gap-2 text-primary">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: PENDING_COLOR }} /> Pending
              </dt>
              <dd className="text-primary">{pending}</dd>
            </div>
            <div className="flex justify-between py-2">
              <dt className="flex items-center gap-2 text-primary">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: COMPLETED_COLOR }} /> Completed
              </dt>
              <dd className="text-primary">{progress.by_state_group.completed}</dd>
            </div>
            <div className="py-2 text-secondary">Other states</div>
            <div className="flex justify-between py-2">
              <dt className="text-primary">Backlog</dt>
              <dd className="text-primary">{progress.by_state_group.backlog}</dd>
            </div>
            <div className="flex justify-between py-2">
              <dt className="text-primary">Cancelled</dt>
              <dd className="text-primary">{progress.by_state_group.cancelled}</dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );
}
