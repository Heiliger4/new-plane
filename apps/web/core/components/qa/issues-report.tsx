import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import type { TQaIssuesReport } from "@plane/types";
import { Loader } from "@plane/ui";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaEmpty, QaStatTile } from "./common";
import { QA_SERIES } from "./constants";
import { Meter, Panel } from "./report";
import { useQaTracker } from "./tracker-context";
import { useQaMembers } from "./use-qa";

type Props = { workspaceSlug: string; projectId: string };

const OPENED_CLASS = "bg-accent-primary";
const RESOLVED_CLASS = QA_SERIES[0].className;

const shortDay = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" });

/** Opened against resolved, a pair of bars per week, with the counts on hover. */
function Weeks(props: { weeks: TQaIssuesReport["weeks"] }) {
  const { weeks } = props;
  const top = Math.max(1, ...weeks.flatMap((w) => [w.opened, w.resolved]));
  return (
    <div className="py-2">
      <div className="mb-3 flex gap-4 text-12 text-secondary">
        <span className="flex items-center gap-1.5">
          <span className={`h-2.5 w-2.5 rounded-sm ${OPENED_CLASS}`} /> Opened
        </span>
        <span className="flex items-center gap-1.5">
          <span className={`h-2.5 w-2.5 rounded-sm ${RESOLVED_CLASS}`} /> Resolved
        </span>
      </div>
      <div className="flex h-36 items-end gap-3 border-b border-subtle">
        {weeks.map((w) => (
          <div
            key={w.start}
            className="group flex h-full flex-1 items-end justify-center gap-0.5 rounded-t hover:bg-layer-1"
            title={`Week of ${shortDay(w.start)}: ${w.opened} opened, ${w.resolved} resolved`}
          >
            {[
              { key: "opened", value: w.opened, className: OPENED_CLASS },
              { key: "resolved", value: w.resolved, className: RESOLVED_CLASS },
            ].map((bar) => (
              <span
                key={bar.key}
                className={`w-full max-w-4 rounded-t ${bar.className}`}
                style={{ height: bar.value ? `${(bar.value / top) * 100}%` : 0, minHeight: bar.value ? 2 : 0 }}
              />
            ))}
          </div>
        ))}
      </div>
      <div className="mt-1 flex gap-3">
        {weeks.map((w) => (
          <span key={w.start} className="flex-1 text-center text-11 text-tertiary">
            {shortDay(w.start)}
          </span>
        ))}
      </div>
    </div>
  );
}

/** The report of the chosen tracker's issues across the project. */
export const QaIssuesReport = observer(function QaIssuesReport(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { tracker } = useQaTracker();
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const { data, isLoading } = useSWR(tracker ? `QA_ISSUES_REPORT_${projectId}_${tracker.id}` : null, () =>
    qaService.issuesReport(workspaceSlug, projectId)
  );

  if (isLoading || !data)
    return (
      <Loader className="space-y-3">
        <Loader.Item height="90px" />
        <Loader.Item height="300px" />
      </Loader>
    );
  if (!data.total) return <QaEmpty title="No issues yet">The report fills in as issues are raised.</QaEmpty>;

  const unassigned = data.unassigned.count;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-3">
        <QaStatTile label="Open" value={data.open} hint={`of ${data.total} issues`} />
        <QaStatTile
          label="Resolved"
          value={data.resolved}
          hint={`${Math.round((data.resolved * 100) / data.total)}%`}
        />
        <QaStatTile label="Opened this week" value={data.opened_last_7_days} hint="last 7 days" />
        <QaStatTile label="Resolved this week" value={data.resolved_last_7_days} hint="last 7 days" />
        <QaStatTile
          label="Open for"
          value={`${data.average_open_age_days}d`}
          hint={`average · oldest ${data.oldest_open_age_days}d`}
        />
        <QaStatTile label="Unassigned" value={data.unassigned_open} hint="open" />
      </div>

      <Panel title="Opened and resolved, by week">
        <Weeks weeks={data.weeks} />
      </Panel>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Panel title="By status">
          {data.by_status.map((s) => (
            <Meter
              key={s.id ?? "none"}
              label={s.name}
              count={s.count}
              whole={data.total}
              color={s.color || undefined}
            />
          ))}
        </Panel>
        <Panel title="By assignee · open">
          {data.by_assignee.map((a) => (
            <Meter key={a.user_id} label={`${nameOf(a.user_id)} (${a.count})`} count={a.open} whole={data.open} />
          ))}
          {unassigned > 0 && (
            <Meter
              label={`Unassigned (${unassigned})`}
              count={data.unassigned.open}
              whole={data.open}
              barClass="bg-layer-3"
            />
          )}
        </Panel>
        <Panel title="By severity">
          {data.by_severity.map((o) => (
            <Meter
              key={o.key || "none"}
              label={o.name}
              count={o.count}
              whole={data.total}
              color={o.color || undefined}
            />
          ))}
        </Panel>
        <Panel title="By priority">
          {data.by_priority.map((o) => (
            <Meter
              key={o.key || "none"}
              label={o.name}
              count={o.count}
              whole={data.total}
              color={o.color || undefined}
            />
          ))}
        </Panel>
        {data.by_module.some((m) => m.id) && (
          <Panel title="By module · open">
            {data.by_module.map((m) => (
              <Meter key={m.id ?? "none"} label={`${m.name} (${m.count})`} count={m.open} whole={data.open} />
            ))}
          </Panel>
        )}
        {data.by_environment.some((e) => e.name !== "None") && (
          <Panel title="By environment">
            {data.by_environment.map((e) => (
              <Meter key={e.name} label={e.name} count={e.count} whole={data.total} />
            ))}
          </Panel>
        )}
      </div>
    </div>
  );
});

/** Every tracker of the project at a glance: what QA has tested, passed and failed, and each tracker's issues. */
export const QaTrackersReport = observer(function QaTrackersReport(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { data, isLoading } = useSWR(`QA_TRACKERS_REPORT_${projectId}`, () =>
    qaService.trackersReport(workspaceSlug, projectId)
  );
  if (isLoading || !data)
    return (
      <Loader className="space-y-3">
        <Loader.Item height="160px" />
        <Loader.Item height="160px" />
      </Loader>
    );
  if (!data.length) return <QaEmpty title="No reports to show">No tracker's report is open to you.</QaEmpty>;
  return (
    <div className="flex flex-col gap-4">
      {data.map((row) => {
        const t = row.tests?.totals;
        const issues = row.issues;
        return (
          <section key={row.tracker.id} className="rounded-lg border border-subtle">
            <header className="flex flex-wrap items-center gap-2 border-b border-subtle px-4 py-3">
              <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: row.tracker.color }} />
              <h2 className="text-14 font-semibold text-primary">{row.tracker.name}</h2>
              <span className="text-12 text-tertiary">
                {issues.total} issues · {issues.open} open · {issues.resolved} resolved
                {row.tests && ` · ${row.tests.cases.toLocaleString()} test cases`}
              </span>
            </header>
            <div className={row.tests ? "grid grid-cols-1 gap-4 p-4 xl:grid-cols-2" : "p-4"}>
              {row.tests && t && (
                <div>
                  <h3 className="mb-1 text-12 font-semibold tracking-wide text-tertiary uppercase">
                    Testing · each case's latest result
                  </h3>
                  <Meter label="Tested" count={t.executed} whole={t.total} strong />
                  <Meter label="Passed" count={t.passed} whole={t.total} barClass={QA_SERIES[0].className} />
                  <Meter label="Failed" count={t.failed} whole={t.total} barClass={QA_SERIES[1].className} />
                  <Meter label="Blocked" count={t.blocked} whole={t.total} barClass={QA_SERIES[2].className} />
                  <Meter label="Not run" count={t.not_run} whole={t.total} barClass="bg-layer-3" />
                  {row.tests.runs.length > 0 && (
                    <p className="mt-2 text-11 text-tertiary">
                      Latest runs: {row.tests.runs.map((r) => `${r.module}: ${r.name}`).join(" · ")}
                    </p>
                  )}
                </div>
              )}
              <div>
                <h3 className="mb-1 text-12 font-semibold tracking-wide text-tertiary uppercase">Issues</h3>
                <Meter label="Open" count={issues.open} whole={issues.total} strong />
                <Meter label="Resolved" count={issues.resolved} whole={issues.total} barClass={RESOLVED_CLASS} />
                {issues.by_severity
                  .filter((s) => s.count)
                  .map((s) => (
                    <Meter
                      key={s.key || "none"}
                      label={`${s.name} (${s.open} open)`}
                      count={s.count}
                      whole={issues.total}
                      color={s.color || undefined}
                    />
                  ))}
              </div>
            </div>
          </section>
        );
      })}
    </div>
  );
});
