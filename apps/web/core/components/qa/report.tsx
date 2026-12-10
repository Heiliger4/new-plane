import { useCallback, useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { Download, Printer } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaCounts, TQaRunSummary } from "@plane/types";
import { Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUser } from "@/hooks/store/user";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaSelect } from "./select";
import { QaEmpty, QaResultBar, QaResultLegend, QaRunPicker, QaStatTile } from "./common";
import { QA_SERIES, qaPath } from "./constants";
import { useQaResultValues } from "./result-values";
import { fileName, qaToastError, saveBlob } from "./helpers";
import { useQaModule } from "./module-context";
import { QaPrintReport } from "./print-report";
import type { TQaPrintData } from "./print-report";
import { pickDefaultRun, useQaMembers, useQaRuns, useQaSummary } from "./use-qa";

type Props = { workspaceSlug: string; projectId: string };
type TServiceRow = TQaRunSummary["services"][number];

const pct = (part: number, whole: number) => (whole ? Math.round((part * 1000) / whole) / 10 : 0);

/** A meter list row: a name, a bar on its own track, the count and the share. */
export function Meter(props: {
  label: string;
  count: number;
  whole: number;
  barClass?: string;
  /** a colour of the tracker's lists, in place of barClass */
  color?: string;
  strong?: boolean;
}) {
  const share = pct(props.count, props.whole);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_64px_56px] items-center gap-x-3 gap-y-1 py-1.5 text-13 sm:grid-cols-[minmax(0,1fr)_64px_56px_minmax(120px,40%)]">
      <span className={cn("truncate", props.strong ? "font-semibold text-primary" : "text-secondary")}>
        {props.label}
      </span>
      <span className="text-right font-medium text-primary">{props.count.toLocaleString()}</span>
      <span className="text-right text-12 text-tertiary">{share}%</span>
      <span className="col-span-3 h-2 overflow-hidden rounded bg-layer-1 sm:col-span-1" aria-hidden="true">
        <span
          className={cn("block h-full rounded", props.barClass ?? "bg-accent-primary")}
          style={{ width: `${share}%`, ...(props.color ? { backgroundColor: props.color } : {}) }}
        />
      </span>
    </div>
  );
}

export function Panel(props: {
  title: string;
  children: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("flex flex-col rounded-lg border border-subtle", props.className)}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-subtle px-4 py-3">
        <h2 className="text-14 font-semibold text-primary">{props.title}</h2>
        {props.action}
      </div>
      <div className="px-4 py-2">{props.children}</div>
    </section>
  );
}

/** Result distribution: one whole in its parts, as a tall segmented bar with every part named and counted. */
function Distribution(props: { totals: TQaCounts }) {
  const t = props.totals;
  const other = t.not_run + t.deferred + t.not_applicable;
  const parts = [
    ...QA_SERIES.map((s) => ({ key: s.key, label: s.label, count: t[s.key], className: s.className })),
    { key: "other", label: "Not run, deferred or N/A", count: other, className: "bg-layer-2" },
  ].filter((p) => p.count > 0);
  return (
    <div className="flex flex-col gap-3 py-2">
      <div className="flex h-10 w-full gap-0.5 overflow-hidden rounded" role="img" aria-label="Result distribution">
        {parts.map((p) => (
          <span
            key={p.key}
            title={`${p.label}: ${p.count.toLocaleString()} (${pct(p.count, t.total)}%)`}
            className={cn("h-full rounded first:rounded-l last:rounded-r", p.className)}
            style={{ width: `${pct(p.count, t.total)}%` }}
          />
        ))}
      </div>
      <ul className="grid grid-cols-1 gap-1.5 text-13 sm:grid-cols-2">
        {parts.map((p) => (
          <li key={p.key} className="flex items-center gap-2">
            <span className={cn("h-3 w-3 flex-shrink-0 rounded-sm", p.className)} />
            <span className="flex-1 text-secondary">{p.label}</span>
            <span className="font-medium text-primary">{p.count.toLocaleString()}</span>
            <span className="w-12 text-right text-12 text-tertiary">{pct(p.count, t.total)}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Progress by service: one stacked bar per service on a shared count scale, with the numbers on hover. */
function ProgressByService(props: { services: TServiceRow[] }) {
  const max = Math.max(...props.services.map((s) => s.total), 1);
  const [hover, setHover] = useState<string>();
  return (
    <div className="flex flex-col gap-3 py-2">
      <QaResultLegend />
      <div className="flex flex-col">
        {props.services.map((s) => {
          const shown = hover === s.service_id;
          return (
            <div
              key={s.service_id}
              className="relative grid grid-cols-[minmax(110px,180px)_minmax(0,1fr)] items-center gap-3 py-1"
              onMouseEnter={() => setHover(s.service_id)}
              onMouseLeave={() => setHover(undefined)}
              onFocus={() => setHover(s.service_id)}
              onBlur={() => setHover(undefined)}
              tabIndex={0}
              role="group"
              aria-label={`${s.name}: ${s.total} cases, ${s.passed} passed, ${s.failed} failed, ${s.blocked} blocked, ${s.not_run} not run`}
            >
              <span className="truncate text-right text-12 text-secondary">{s.name}</span>
              <div className="flex h-4 items-center">
                <div
                  className={cn(
                    "flex h-full gap-0.5 overflow-hidden rounded bg-layer-1",
                    shown && "ring-1 ring-accent-strong"
                  )}
                  style={{ width: `${(s.total / max) * 100}%` }}
                >
                  {QA_SERIES.map((series) =>
                    s[series.key] ? (
                      <span
                        key={series.key}
                        className={cn("h-full rounded first:rounded-l last:rounded-r", series.className)}
                        style={{ width: `${(s[series.key] / Math.max(s.total, 1)) * 100}%` }}
                      />
                    ) : null
                  )}
                </div>
              </div>
              {shown && (
                <div className="shadow-md pointer-events-none absolute top-full left-[190px] z-10 mt-0.5 rounded-md border border-subtle bg-surface-1 px-3 py-2 text-12">
                  <div className="mb-1 font-semibold text-primary">{s.name}</div>
                  <div className="grid grid-cols-[auto_auto] gap-x-4 text-secondary">
                    <span>Cases</span>
                    <span className="text-right text-primary">{s.total}</span>
                    {QA_SERIES.map((series) => (
                      <span key={series.key} className="contents">
                        <span>{series.label}</span>
                        <span className="text-right text-primary">{s[series.key]}</span>
                      </span>
                    ))}
                    <span>Not run</span>
                    <span className="text-right text-primary">{s.not_run}</span>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
      <div className="grid grid-cols-[minmax(110px,180px)_minmax(0,1fr)] gap-3 text-11 text-tertiary">
        <span />
        <div className="flex justify-between">
          <span>0</span>
          <span>{Math.round(max / 2)}</span>
          <span>{max} cases</span>
        </div>
      </div>
    </div>
  );
}

const SORTS: { key: string; label: string; sort: (a: TServiceRow, b: TServiceRow) => number }[] = [
  { key: "name", label: "Service name", sort: (a, b) => a.name.localeCompare(b.name) },
  { key: "failed", label: "Most failed", sort: (a, b) => b.failed - a.failed || a.name.localeCompare(b.name) },
  { key: "blocked", label: "Most blocked", sort: (a, b) => b.blocked - a.blocked || a.name.localeCompare(b.name) },
  {
    key: "least",
    label: "Least executed",
    sort: (a, b) => a.executed_pct - b.executed_pct || a.name.localeCompare(b.name),
  },
];

/** Project → QA → Report: the Test Report of the old workbook, for one module and run, always current. */
export const QaReport = observer(function QaReport(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { module } = useQaModule();
  const { getProjectById } = useProject();
  const { data: runs, isLoading } = useQaRuns(workspaceSlug, projectId, module?.id);
  const [runId, setRunId] = useState<string>();
  const run = runs?.find((r) => r.id === runId) ?? pickDefaultRun(runs);
  const { data: summary } = useQaSummary(workspaceSlug, projectId, run?.id);
  const { blocked: blockedValues } = useQaResultValues(workspaceSlug);
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const [drillId, setDrillId] = useState<string>();
  const [qaFilter, setQaFilter] = useState("");
  const [sortKey, setSortKey] = useState("name");
  const [exporting, setExporting] = useState(false);
  const [preparingPrint, setPreparingPrint] = useState(false);
  const [printData, setPrintData] = useState<TQaPrintData>();
  const endPrint = useCallback(() => setPrintData(undefined), []);
  const { data: currentUser } = useUser();

  const services = useMemo(() => summary?.services ?? [], [summary]);
  const drill = services.find((s) => s.service_id === drillId) ?? services[0];
  const progressRows = useMemo(() => {
    const sort = SORTS.find((s) => s.key === sortKey) ?? SORTS[0];
    const rows = services.filter((s) => !qaFilter || s.qa_ids.includes(qaFilter));
    // on a copy; toSorted is newer than the build target
    // oxlint-disable-next-line unicorn/no-array-sort
    return [...rows].sort(sort.sort);
  }, [services, qaFilter, sortKey]);
  const qaIds = useMemo(() => Array.from(new Set(services.flatMap((s) => s.qa_ids))), [services]);

  if (isLoading)
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="90px" />
        <Loader.Item height="300px" />
      </Loader>
    );
  if (!module || !run)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="No report yet">The report shows once this module has a test run.</QaEmpty>
      </div>
    );

  const t = summary?.totals;
  const reasons = t ? blockedValues.map((r) => ({ ...r, count: t.blocked_reasons[r.key] ?? 0 })) : [];
  const mainReason = reasons.reduce<(typeof reasons)[number] | undefined>(
    (best, r) => (r.count > (best?.count ?? 0) ? r : best),
    undefined
  );

  const preparePrint = async () => {
    if (!summary) return;
    setPreparingPrint(true);
    try {
      const [failed, trackers] = await Promise.all([
        qaService.listResults(workspaceSlug, projectId, run.id, { result: "failed" }),
        // a report the person may not see is left out, not an error
        qaService.trackersReport(workspaceSlug, projectId).catch(() => undefined),
      ]);
      setPrintData({
        projectName: getProjectById(projectId)?.name ?? "",
        moduleName: module.name,
        run,
        summary,
        failed,
        serviceNames: Object.fromEntries(services.map((s) => [s.service_id, s.name])),
        nameOf,
        bugKey: (r) => r.bug?.key ?? null,
        preparedBy: currentUser?.display_name || currentUser?.first_name || "",
        blockedReasons: blockedValues,
        trackers,
      });
    } catch (error) {
      qaToastError(error, "The report could not be prepared");
    } finally {
      setPreparingPrint(false);
    }
  };

  const exportReport = async () => {
    setExporting(true);
    try {
      saveBlob(
        await qaService.exportCases(workspaceSlug, projectId, module.id, run.id),
        fileName(getProjectById(projectId)?.name, module.name, run.name)
      );
    } catch (error) {
      qaToastError(error, "Export failed");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="flex flex-col gap-5 px-page-x py-5">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="flex-1 text-16 font-semibold text-primary">
          {getProjectById(projectId)?.name} {module.name} · {run.name}
        </h1>
        <QaRunPicker runs={runs} value={run.id} onChange={setRunId} />
        <Button
          variant="secondary"
          loading={exporting}
          prependIcon={<Download className="h-3.5 w-3.5" />}
          onClick={() => void exportReport()}
        >
          Export to Excel
        </Button>
        <Button
          variant="secondary"
          loading={preparingPrint}
          prependIcon={<Printer className="h-3.5 w-3.5" />}
          onClick={() => void preparePrint()}
        >
          Print report
        </Button>
        {printData && <QaPrintReport data={printData} onDone={endPrint} />}
      </div>

      {t && (
        <>
          <div className="flex flex-wrap gap-3">
            <QaStatTile label="Total scope" value={t.total.toLocaleString()} hint="100% target scope" />
            <QaStatTile label="Executed" value={t.executed.toLocaleString()} hint={`${t.executed_pct}% executed`} />
            <QaStatTile
              label="Passed (combined)"
              value={t.passed.toLocaleString()}
              hint={`${t.pass_rate}% pass rate`}
              tone="text-success-primary"
            />
            <QaStatTile
              label="Failed"
              value={t.failed.toLocaleString()}
              hint={`${pct(t.failed, t.total)}% defect rate`}
              tone="text-danger-primary"
            />
            <QaStatTile
              label="Blocked"
              value={t.blocked.toLocaleString()}
              hint={`${pct(t.blocked, t.total)}% blocked`}
              tone="text-warning-primary"
            />
            <QaStatTile
              label="Not started"
              value={t.not_run.toLocaleString()}
              hint={`${pct(t.not_run, t.total)}% remaining`}
            />
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <Panel title="Release metrics and breakdown">
              <Meter label="Total number of test cases" count={t.total} whole={t.total} strong />
              <Meter label="Test cases executed" count={t.executed} whole={t.total} />
              <Meter
                label="Test cases passed (combined)"
                count={t.passed}
                whole={t.total}
                barClass={QA_SERIES[0].className}
              />
              <Meter label="Test cases failed" count={t.failed} whole={t.total} barClass={QA_SERIES[1].className} />
              <Meter label="Test cases blocked" count={t.blocked} whole={t.total} barClass={QA_SERIES[2].className} />
              <Meter label="Not applicable (N/A)" count={t.not_applicable} whole={t.total} barClass="bg-layer-3" />
              <Meter label="Test cases deferred" count={t.deferred} whole={t.total} barClass="bg-layer-3" />
              <Meter label="Not started (remaining)" count={t.not_run} whole={t.total} barClass="bg-layer-3" />
              <Meter
                label="Not ready for test (blocked + deferred)"
                count={t.blocked + t.deferred}
                whole={t.total}
                barClass={QA_SERIES[2].className}
              />
              <Meter
                label="Quality gate clearance (passed / total)"
                count={t.passed}
                whole={t.total}
                barClass={QA_SERIES[0].className}
                strong
              />
            </Panel>

            <div className="flex flex-col gap-5">
              <Panel title="By assigned QA">
                <table className="w-full text-13">
                  <thead>
                    <tr className="text-left text-11 font-semibold text-tertiary">
                      <th className="py-1.5">Assigned QA</th>
                      <th className="py-1.5 text-right">Total</th>
                      <th className="py-1.5 text-right">Executed</th>
                      <th className="py-1.5 text-right">Passed</th>
                      <th className="py-1.5 text-right">Failed</th>
                      <th className="py-1.5 text-right">Blocked</th>
                      <th className="py-1.5 text-right">Not started</th>
                      <th className="py-1.5 text-right" title="Executed out of all their cases">
                        Coverage
                      </th>
                      <th className="py-1.5 text-right" title="Passed out of executed">
                        Pass rate
                      </th>
                      <th className="w-28 py-1.5 pl-3">Progress</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.qa.map((row) => (
                      <tr key={row.assigned_qa_id ?? "none"} className="border-t border-subtle">
                        <td className="py-1.5">{row.assigned_qa_id ? nameOf(row.assigned_qa_id) : "Not assigned"}</td>
                        <td className="py-1.5 text-right">{row.total.toLocaleString()}</td>
                        <td className="py-1.5 text-right">{row.executed.toLocaleString()}</td>
                        <td className="py-1.5 text-right">{row.passed.toLocaleString()}</td>
                        <td className="py-1.5 text-right">{row.failed}</td>
                        <td className="py-1.5 text-right">{row.blocked}</td>
                        <td className="py-1.5 text-right">{row.not_run}</td>
                        <td className="py-1.5 text-right font-semibold text-primary">
                          {pct(row.executed, row.total)}%
                        </td>
                        <td className="py-1.5 text-right text-success-primary">{pct(row.passed, row.executed)}%</td>
                        <td className="py-1.5 pl-3">
                          <QaResultBar counts={row} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Panel>

              <Panel title="Blocked root cause">
                <Meter
                  label="Total blocked test cases"
                  count={t.blocked}
                  whole={t.blocked}
                  strong
                  barClass={QA_SERIES[2].className}
                />
                {reasons.map((r) => (
                  <Meter
                    key={r.key}
                    label={`Blocked by ${r.label.toLowerCase()}`}
                    count={r.count}
                    whole={t.blocked}
                    barClass={QA_SERIES[2].className}
                  />
                ))}
                {mainReason && (
                  <div className="mt-2 mb-1 flex flex-wrap items-center gap-2 rounded-md border border-warning-subtle bg-warning-subtle px-3 py-2 text-13">
                    <span className="font-semibold text-warning-primary">Main root cause</span>
                    <span className="text-primary">{mainReason.label}</span>
                    <span className="text-12 text-secondary">{pct(mainReason.count, t.blocked)}% of blocked</span>
                  </div>
                )}
              </Panel>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            <Panel
              title="Service drill-down"
              action={
                <QaSelect
                  variant="inline"
                  ariaLabel="Choose a service"
                  value={drill?.service_id ?? ""}
                  onChange={setDrillId}
                  options={services.map((s) => ({ value: s.service_id, label: s.name }))}
                />
              }
            >
              {drill && (
                <>
                  <div className="flex flex-wrap justify-between gap-2 py-1.5 text-13">
                    <Link
                      className="text-accent-primary hover:underline"
                      href={`${qaPath(workspaceSlug, projectId, "cases")}?service=${drill.service_id}`}
                    >
                      Open {drill.name} →
                    </Link>
                    <span className="text-secondary">
                      QA: {drill.qa_ids.length ? drill.qa_ids.map((id) => nameOf(id)).join(", ") : "—"}
                    </span>
                  </div>
                  <Meter label="Total test cases" count={drill.total} whole={drill.total} strong />
                  <Meter label="Executed" count={drill.executed} whole={drill.total} />
                  <Meter
                    label="Passed (combined)"
                    count={drill.passed}
                    whole={drill.total}
                    barClass={QA_SERIES[0].className}
                  />
                  <Meter label="Failed" count={drill.failed} whole={drill.total} barClass={QA_SERIES[1].className} />
                  <Meter label="Blocked" count={drill.blocked} whole={drill.total} barClass={QA_SERIES[2].className} />
                  <Meter
                    label="Not applicable (N/A)"
                    count={drill.not_applicable}
                    whole={drill.total}
                    barClass="bg-layer-3"
                  />
                  <Meter label="Deferred" count={drill.deferred} whole={drill.total} barClass="bg-layer-3" />
                  <Meter label="Not started" count={drill.not_run} whole={drill.total} barClass="bg-layer-3" />
                  {blockedValues.map((r) => (
                    <Meter
                      key={r.key}
                      label={`${r.short}: ${r.label.toLowerCase()}`}
                      count={drill.blocked_reasons[r.key] ?? 0}
                      whole={drill.total}
                      barClass={QA_SERIES[2].className}
                    />
                  ))}
                  {drill.remark && <p className="py-2 text-13 text-secondary">Remark: {drill.remark}</p>}
                </>
              )}
            </Panel>

            <Panel
              title="Service progress"
              action={
                <div className="flex flex-wrap items-center gap-2 text-12">
                  <QaSelect
                    variant="inline"
                    ariaLabel="Assigned QA"
                    prefix="QA:"
                    value={qaFilter}
                    onChange={setQaFilter}
                    options={[{ value: "", label: "All" }, ...qaIds.map((id) => ({ value: id, label: nameOf(id) }))]}
                  />
                  <QaSelect
                    variant="inline"
                    ariaLabel="Sort by"
                    prefix="Sort by:"
                    value={sortKey}
                    onChange={setSortKey}
                    options={SORTS.map((s) => ({ value: s.key, label: s.label }))}
                  />
                  <span className="text-tertiary">
                    {progressRows.length} of {services.length} services
                  </span>
                </div>
              }
            >
              <div className="overflow-x-auto">
                <table className="w-full min-w-[620px] text-13">
                  <thead>
                    <tr className="text-left text-11 font-semibold text-tertiary">
                      <th className="py-1.5">Service</th>
                      <th className="py-1.5 text-right">Total</th>
                      <th className="py-1.5 text-right">Executed</th>
                      <th className="py-1.5 text-right">Exec %</th>
                      <th className="py-1.5 text-right">Failed</th>
                      <th className="py-1.5 text-right">Blocked</th>
                      <th className="py-1.5 text-right">Pass %</th>
                      <th className="py-1.5 pl-4">Assigned QA</th>
                    </tr>
                  </thead>
                  <tbody>
                    {progressRows.map((s) => (
                      <tr
                        key={s.service_id}
                        className={cn("border-t border-subtle", s.service_id === drill?.service_id && "bg-layer-1")}
                      >
                        <td className="py-1.5">
                          <button
                            type="button"
                            className="text-left text-primary hover:underline"
                            onClick={() => setDrillId(s.service_id)}
                          >
                            {s.name}
                          </button>
                        </td>
                        <td className="py-1.5 text-right">{s.total}</td>
                        <td className="py-1.5 text-right">{s.executed}</td>
                        <td className="py-1.5 text-right">{s.executed_pct}%</td>
                        <td className={cn("py-1.5 text-right", s.failed ? "text-danger-primary" : "text-tertiary")}>
                          {s.failed}
                        </td>
                        <td className={cn("py-1.5 text-right", s.blocked ? "text-warning-primary" : "text-tertiary")}>
                          {s.blocked}
                        </td>
                        <td className="py-1.5 text-right">{s.pass_rate}%</td>
                        <td className="py-1.5 pl-4 text-12 text-secondary">
                          {s.qa_ids.length ? s.qa_ids.map((id) => nameOf(id)).join(", ") : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            <Panel title="Result distribution">
              <Distribution totals={t} />
            </Panel>
            <Panel title="Progress by service">
              <ProgressByService services={services} />
            </Panel>
          </div>
        </>
      )}
    </div>
  );
});
