import Link from "next/link";
import type { TPlanDeliverable, TProjectPlan } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { STATUS_META, shortDate } from "../helpers";

type Props = { plan: TProjectPlan; deliverableHref: (id: string) => string };

const DAY = 86_400_000;
const toTime = (value: string | null) => (value ? new Date(`${value.slice(0, 10)}T00:00:00`).getTime() : null);

/** Gantt view: each deliverable's current dates in its status colour, the baseline in grey under it. */
export function PlanTimeline(props: Props) {
  const { plan, deliverableHref } = props;
  const today = new Date(new Date().toDateString()).getTime();
  const dated = plan.deliverables.filter((row) => row.due_date);
  const times = dated.flatMap((row) =>
    [row.start_date, row.due_date, row.baseline_due_date].map(toTime).filter((t): t is number => t !== null)
  );
  if (!times.length)
    return (
      <div className="px-page-x py-10 text-center text-13 text-tertiary">Give deliverables dates to see them here.</div>
    );

  const first = new Date(Math.min(...times, today));
  const last = new Date(Math.max(...times, today));
  const start = new Date(first.getFullYear(), first.getMonth(), 1).getTime();
  const end = new Date(last.getFullYear(), last.getMonth() + 1, 1).getTime();
  const span = end - start;
  const pct = (time: number) => `${((time - start) / span) * 100}%`;
  const months: { label: string; left: string }[] = [];
  for (let month = new Date(start); month.getTime() < end; month.setMonth(month.getMonth() + 1)) {
    months.push({ label: month.toLocaleDateString("en-US", { month: "short" }), left: pct(month.getTime()) });
  }

  const bar = (from: number | null, to: number | null) => {
    if (to === null) return null;
    const begin = from ?? to - 7 * DAY;
    return { left: pct(begin), width: `${Math.max(((to - begin) / span) * 100, 0.6)}%` };
  };

  const row = (deliverable: TPlanDeliverable) => {
    const current = bar(toTime(deliverable.start_date), toTime(deliverable.due_date));
    const baseline = deliverable.baseline_due_date
      ? bar(toTime(deliverable.start_date), toTime(deliverable.baseline_due_date))
      : null;
    return (
      <div key={deliverable.id} className="flex items-center border-t border-subtle">
        <Link
          href={deliverableHref(deliverable.id)}
          className="w-64 flex-shrink-0 truncate px-3 py-1.5 pl-6 text-12 text-secondary hover:text-primary"
          title={deliverable.name}
        >
          {deliverable.name}
        </Link>
        <div className="relative h-8 flex-grow">
          {baseline && deliverable.slip_days > 0 && (
            <div className="absolute top-5 h-1 rounded-full bg-layer-3" style={baseline} title="Baseline" />
          )}
          {current ? (
            <div
              className={cn("absolute top-2 h-3 rounded", STATUS_META[deliverable.status].bar)}
              style={current}
              title={`${shortDate(deliverable.start_date) || "?"} – ${shortDate(deliverable.due_date)} · ${deliverable.progress}%`}
            />
          ) : (
            <span className="absolute top-2 left-1 text-11 text-tertiary">No date</span>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="px-page-x pb-8">
      <div className="overflow-x-auto rounded-md border border-subtle">
        <div className="min-w-[900px]">
          <div className="flex bg-layer-1 text-12 text-tertiary">
            <div className="w-64 flex-shrink-0 px-3 py-2 font-medium">Phase</div>
            <div className="relative flex-grow">
              {months.map((month) => (
                <span
                  key={month.left}
                  className="absolute top-2 border-l border-subtle pl-1"
                  style={{ left: month.left }}
                >
                  {month.label}
                </span>
              ))}
            </div>
          </div>
          <div className="relative">
            <div
              className="pointer-events-none absolute top-0 bottom-0 z-10 w-px bg-danger-primary"
              style={{ left: `calc(16rem + (100% - 16rem) * ${(today - start) / span})` }}
              title="Today"
            />
            {plan.phases.map((phase) => {
              const rows = plan.deliverables.filter((deliverable) => deliverable.phase_id === phase.id);
              if (!rows.length) return null;
              return (
                <div key={phase.id}>
                  <div className="border-t border-subtle bg-layer-1/50 px-3 py-1.5 text-12 font-medium text-primary">
                    {phase.name}
                  </div>
                  {rows.map(row)}
                </div>
              );
            })}
          </div>
        </div>
      </div>
      <div className="mt-3 flex gap-4 text-11 text-tertiary">
        <span className="flex items-center gap-1">
          <span className="h-1 w-4 rounded-full bg-layer-3" /> baseline
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2 w-4 rounded bg-warning-primary" /> current dates
        </span>
        <span className="flex items-center gap-1">
          <span className="h-3 w-px bg-danger-primary" /> today
        </span>
      </div>
    </div>
  );
}
