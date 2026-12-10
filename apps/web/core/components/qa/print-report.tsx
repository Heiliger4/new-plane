import { useEffect } from "react";
import { createPortal } from "react-dom";
// plane imports
import type { TQaRunSummary, TQaTestResult, TQaTestRun, TQaTrackersReportRow } from "@plane/types";
import { renderFormattedDate } from "@plane/utils";
// local imports
import { useQaOptions } from "./result-values";

export type TQaPrintData = {
  projectName: string;
  moduleName: string;
  run: TQaTestRun;
  summary: TQaRunSummary;
  failed: TQaTestResult[];
  serviceNames: Record<string, string>;
  nameOf: (id: string | null | undefined) => string;
  bugKey: (result: TQaTestResult) => string | null;
  preparedBy: string;
  /** the workspace's blocked result values */
  blockedReasons: { key: string; label: string; short: string }[];
  /** every tracker of the project at a glance (those whose report the person may see) */
  trackers?: TQaTrackersReportRow[];
};

const pct = (part: number, whole: number) => (whole ? Math.round((part * 1000) / whole) / 10 : 0);
const n = (value: number) => value.toLocaleString();

/**
 * Print styles, kept here so the report prints the same in light and dark mode: only the report is printed,
 * on A4, with its own colours. Result colours match the app's charts (light steps).
 */
const STYLES = `
.qpr { display: none; }
@media print {
  @page { size: A4; margin: 14mm 12mm 18mm; }
  html.qa-printing, html.qa-printing body { background: #fff !important; height: auto !important; overflow: visible !important; }
  html.qa-printing body > *:not(.qpr) { display: none !important; }
  html.qa-printing .qpr { display: block; }
}
.qpr { font-family: Inter, system-ui, sans-serif; color: #1c2024; font-size: 10pt; line-height: 1.45;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.qpr h1 { font-size: 20pt; margin: 0; font-weight: 700; letter-spacing: -0.01em; }
.qpr h2 { font-size: 12pt; margin: 0 0 6pt; font-weight: 700; color: #1c2024; }
.qpr .band { border-top: 4pt solid #A03A43; padding-top: 10pt; display: flex; justify-content: space-between; gap: 16pt; }
.qpr .eyebrow { color: #A03A43; font-weight: 700; font-size: 8.5pt; letter-spacing: 0.08em; text-transform: uppercase; }
.qpr .sub { color: #5b6068; font-size: 11pt; margin-top: 2pt; }
.qpr .meta { display: grid; grid-template-columns: auto auto; gap: 2pt 10pt; font-size: 8.5pt; color: #5b6068; align-content: start; }
.qpr .meta b { color: #1c2024; font-weight: 600; }
.qpr section { margin-top: 14pt; break-inside: avoid; }
.qpr section.flow { break-inside: auto; }
.qpr .summary { background: #f7f3f3; border-left: 3pt solid #A03A43; padding: 8pt 10pt; font-size: 10pt; }
.qpr .kpis { display: grid; grid-template-columns: repeat(6, 1fr); gap: 6pt; }
.qpr .kpi { border: 0.75pt solid #e4e6ea; border-radius: 4pt; padding: 6pt 7pt; }
.qpr .kpi .label { font-size: 7.5pt; color: #5b6068; text-transform: uppercase; letter-spacing: 0.04em; }
.qpr .kpi .value { font-size: 16pt; font-weight: 700; margin-top: 1pt; }
.qpr .kpi .hint { font-size: 7.5pt; color: #5b6068; }
.qpr .bar { display: flex; gap: 1.5pt; height: 12pt; border-radius: 3pt; overflow: hidden; background: #edeef0; }
.qpr .bar span { display: block; height: 100%; }
.qpr .mini { display: flex; gap: 1pt; height: 5pt; border-radius: 2pt; overflow: hidden; background: #edeef0; min-width: 60pt; }
.qpr .mini span { display: block; height: 100%; }
.qpr .passed { background: #2E8B57; } .qpr .failed { background: #B42318; } .qpr .blocked { background: #D98E04; }
.qpr .rest { background: #c9cdd3; }
.qpr .legend { display: flex; flex-wrap: wrap; gap: 4pt 14pt; margin-top: 5pt; font-size: 8.5pt; color: #3f4349; }
.qpr .legend i { display: inline-block; width: 7pt; height: 7pt; border-radius: 1.5pt; margin-right: 4pt; vertical-align: -0.5pt; }
.qpr table { width: 100%; border-collapse: collapse; font-size: 8.5pt; }
.qpr thead { display: table-header-group; }
.qpr th { text-align: left; font-weight: 600; color: #5b6068; border-bottom: 1pt solid #1c2024; padding: 4pt 5pt; font-size: 7.5pt;
  text-transform: uppercase; letter-spacing: 0.03em; }
.qpr td { border-bottom: 0.5pt solid #e4e6ea; padding: 3.5pt 5pt; vertical-align: top; }
.qpr tr { break-inside: avoid; }
.qpr .num { text-align: right; font-variant-numeric: tabular-nums; }
.qpr tfoot td { font-weight: 700; border-top: 1pt solid #1c2024; border-bottom: none; }
.qpr .red { color: #B42318; } .qpr .amber { color: #8a5a00; } .qpr .green { color: #17703a; } .qpr .muted { color: #8b9098; }
.qpr .two { display: grid; grid-template-columns: 1fr 1fr; gap: 14pt; }
.qpr .callout { margin-top: 6pt; border: 0.75pt solid #f2d9a6; background: #fffbf0; padding: 5pt 7pt; font-size: 8.5pt; }
.qpr .sign { display: grid; grid-template-columns: 1fr 1fr; gap: 24pt; margin-top: 8pt; }
.qpr .sign div { border-top: 0.75pt solid #1c2024; padding-top: 4pt; font-size: 8.5pt; color: #5b6068; margin-top: 28pt; }
.qpr .foot { margin-top: 18pt; padding-top: 5pt; border-top: 0.5pt solid #e4e6ea; font-size: 7.5pt; color: #8b9098; display: flex; justify-content: space-between; }
`;

function ResultBar(props: { passed: number; failed: number; blocked: number; total: number; mini?: boolean }) {
  const w = (v: number) => `${props.total ? (v / props.total) * 100 : 0}%`;
  return (
    <div className={props.mini ? "mini" : "bar"}>
      {props.passed > 0 && <span className="passed" style={{ width: w(props.passed) }} />}
      {props.failed > 0 && <span className="failed" style={{ width: w(props.failed) }} />}
      {props.blocked > 0 && <span className="blocked" style={{ width: w(props.blocked) }} />}
    </div>
  );
}

/** The four blocked reasons with their counts. */
const blockedReasons = (data: TQaPrintData) =>
  data.blockedReasons.map((r) => ({
    key: r.key,
    label: r.label,
    count: data.summary.totals.blocked_reasons[r.key] ?? 0,
  }));

/** The executive summary, written from the numbers. */
function summaryText(data: TQaPrintData) {
  const t = data.summary.totals;
  const top = blockedReasons(data).reduce((best, r) => (r.count > best.count ? r : best), {
    key: "",
    label: "",
    count: 0,
  });
  const parts = [
    `${data.moduleName} has ${n(t.total)} test cases in ${data.run.name}; ${t.executed_pct}% are executed with a pass rate of ${t.pass_rate}%.`,
    t.failed ? `${n(t.failed)} ${t.failed === 1 ? "case has" : "cases have"} failed.` : "No case has failed.",
    t.blocked
      ? `${n(t.blocked)} ${t.blocked === 1 ? "case is" : "cases are"} blocked, mostly by ${top.label.toLowerCase()} (${top.count}).`
      : "",
    t.not_run
      ? `${n(t.not_run)} ${t.not_run === 1 ? "case remains" : "cases remain"} to be run.`
      : "Every case has been run.",
  ];
  return parts.filter(Boolean).join(" ");
}

/** The printable report. Mounted only while printing; prints itself, then calls onDone. */
export function QaPrintReport(props: { data: TQaPrintData; onDone: () => void }) {
  const { data, onDone } = props;
  const { summary, run } = data;
  const t = summary.totals;
  const { options: severities } = useQaOptions("severity");
  const severityName: Record<string, string> = Object.fromEntries(severities.map((s) => [s.key, s.name]));

  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("qa-printing");
    const finish = () => {
      root.classList.remove("qa-printing");
      onDone();
    };
    window.addEventListener("afterprint", finish, { once: true });
    // print once the report is laid out and the fonts are ready
    const frame = requestAnimationFrame(() => {
      void document.fonts.ready.then(() => window.print());
    });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("afterprint", finish);
      root.classList.remove("qa-printing");
    };
  }, [onDone]);

  const reasons = blockedReasons(data);
  const main = reasons.reduce((best, r) => (r.count > best.count ? r : best), reasons[0]);
  const generated = renderFormattedDate(new Date());
  const period = run.started_at
    ? `${renderFormattedDate(run.started_at)} – ${run.closed_at ? renderFormattedDate(run.closed_at) : "ongoing"}`
    : "Not started";

  return createPortal(
    <div className="qpr">
      <style>{STYLES}</style>

      <div className="band">
        <div>
          <div className="eyebrow">QA Test Report</div>
          <h1>
            {data.projectName} · {data.moduleName}
          </h1>
          <div className="sub">{run.name}</div>
        </div>
        <div className="meta">
          <span>Status</span>
          <b>{run.status === "closed" ? "Closed" : run.status === "active" ? "In progress" : "Planned"}</b>
          <span>Period</span>
          <b>{period}</b>
          {run.build && (
            <>
              <span>Build</span>
              <b>{run.build}</b>
            </>
          )}
          {run.environment && (
            <>
              <span>Environment</span>
              <b>{run.environment}</b>
            </>
          )}
          <span>Generated</span>
          <b>{generated}</b>
          <span>Prepared by</span>
          <b>{data.preparedBy}</b>
        </div>
      </div>

      <section>
        <h2>Executive summary</h2>
        <div className="summary">{summaryText(data)}</div>
      </section>

      <section>
        <div className="kpis">
          {[
            { label: "Total scope", value: n(t.total), hint: "100% target scope" },
            { label: "Executed", value: n(t.executed), hint: `${t.executed_pct}% executed` },
            { label: "Passed", value: n(t.passed), hint: `${t.pass_rate}% pass rate`, tone: "green" },
            { label: "Failed", value: n(t.failed), hint: `${pct(t.failed, t.total)}% defect rate`, tone: "red" },
            { label: "Blocked", value: n(t.blocked), hint: `${pct(t.blocked, t.total)}% blocked`, tone: "amber" },
            { label: "Not started", value: n(t.not_run), hint: `${pct(t.not_run, t.total)}% remaining` },
          ].map((k) => (
            <div key={k.label} className="kpi">
              <div className="label">{k.label}</div>
              <div className={`value ${k.tone ?? ""}`}>{k.value}</div>
              <div className="hint">{k.hint}</div>
            </div>
          ))}
        </div>
      </section>

      {!!data.trackers?.length && (
        <section>
          <h2>Trackers at a glance</h2>
          <table>
            <thead>
              <tr>
                <th>Tracker</th>
                <th className="num">Test cases</th>
                <th className="num">Tested</th>
                <th className="num">Passed</th>
                <th className="num">Failed</th>
                <th className="num">Blocked</th>
                <th className="num">Not run</th>
                <th className="num">Issues</th>
                <th className="num">Open</th>
                <th className="num">Resolved</th>
              </tr>
            </thead>
            <tbody>
              {data.trackers.map((row) => {
                const tt = row.tests?.totals;
                const cell = (value: number | undefined, tone = "") =>
                  tt ? <td className={`num ${tone}`}>{n(value ?? 0)}</td> : <td className="num muted">—</td>;
                return (
                  <tr key={row.tracker.id}>
                    <td>
                      <i
                        style={{
                          display: "inline-block",
                          width: "6pt",
                          height: "6pt",
                          borderRadius: "3pt",
                          marginRight: "4pt",
                          background: row.tracker.color,
                        }}
                      />
                      <b>{row.tracker.name}</b>
                    </td>
                    {row.tests ? <td className="num">{n(row.tests.cases)}</td> : <td className="num muted">—</td>}
                    {cell(tt?.executed)}
                    {cell(tt?.passed, "green")}
                    {cell(tt?.failed, "red")}
                    {cell(tt?.blocked, "amber")}
                    {cell(tt?.not_run)}
                    <td className="num">{n(row.issues.total)}</td>
                    <td className="num red">{n(row.issues.open)}</td>
                    <td className="num green">{n(row.issues.resolved)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="legend">
            Testing counts each test case once, by its latest result across the runs; a case no run has tested counts as
            not run. Issues are all of the tracker&apos;s issues in the project.
          </div>
        </section>
      )}

      <section>
        <h2>Result distribution</h2>
        <ResultBar passed={t.passed} failed={t.failed} blocked={t.blocked} total={t.total} />
        <div className="legend">
          <span>
            <i className="passed" />
            Passed {n(t.passed)} ({pct(t.passed, t.total)}%)
          </span>
          <span>
            <i className="failed" />
            Failed {n(t.failed)} ({pct(t.failed, t.total)}%)
          </span>
          <span>
            <i className="blocked" />
            Blocked {n(t.blocked)} ({pct(t.blocked, t.total)}%)
          </span>
          <span>
            <i className="rest" />
            Not run, deferred or N/A {n(t.not_run + t.deferred + t.not_applicable)}
          </span>
        </div>
      </section>

      <section className="flow">
        <h2>Progress by service</h2>
        <table>
          <thead>
            <tr>
              <th>Service</th>
              <th className="num">Total</th>
              <th className="num">Executed</th>
              <th className="num">Exec %</th>
              <th className="num">Passed</th>
              <th className="num">Failed</th>
              <th className="num">Blocked</th>
              <th className="num">Not run</th>
              <th className="num">Pass %</th>
              <th>Progress</th>
              <th>QA</th>
            </tr>
          </thead>
          <tbody>
            {summary.services.map((s) => (
              <tr key={s.service_id}>
                <td>{s.name}</td>
                <td className="num">{n(s.total)}</td>
                <td className="num">{n(s.executed)}</td>
                <td className="num">{s.executed_pct}%</td>
                <td className="num">{n(s.passed)}</td>
                <td className={`num ${s.failed ? "red" : "muted"}`}>{s.failed}</td>
                <td className={`num ${s.blocked ? "amber" : "muted"}`}>{s.blocked}</td>
                <td className={`num ${s.not_run ? "" : "muted"}`}>{s.not_run}</td>
                <td className="num">{s.pass_rate}%</td>
                <td>
                  <ResultBar passed={s.passed} failed={s.failed} blocked={s.blocked} total={s.total} mini />
                </td>
                <td>{s.qa_ids.map((id) => data.nameOf(id)).join(", ") || "—"}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <td>Total</td>
              <td className="num">{n(t.total)}</td>
              <td className="num">{n(t.executed)}</td>
              <td className="num">{t.executed_pct}%</td>
              <td className="num">{n(t.passed)}</td>
              <td className="num">{t.failed}</td>
              <td className="num">{t.blocked}</td>
              <td className="num">{t.not_run}</td>
              <td className="num">{t.pass_rate}%</td>
              <td colSpan={2} />
            </tr>
          </tfoot>
        </table>
      </section>

      <section className="two">
        <div>
          <h2>By assigned QA</h2>
          <table>
            <thead>
              <tr>
                <th>QA</th>
                <th className="num">Cases</th>
                <th className="num">Executed</th>
                <th className="num">Failed</th>
                <th className="num">Blocked</th>
                <th className="num">Not run</th>
              </tr>
            </thead>
            <tbody>
              {summary.qa.map((q) => (
                <tr key={q.assigned_qa_id ?? "none"}>
                  <td>{q.assigned_qa_id ? data.nameOf(q.assigned_qa_id) : "Not assigned"}</td>
                  <td className="num">{n(q.total)}</td>
                  <td className="num">{q.executed_pct}%</td>
                  <td className="num">{q.failed}</td>
                  <td className="num">{q.blocked}</td>
                  <td className="num">{q.not_run}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div>
          <h2>Blocked root cause</h2>
          <table>
            <thead>
              <tr>
                <th>Reason</th>
                <th className="num">Cases</th>
                <th className="num">Share</th>
              </tr>
            </thead>
            <tbody>
              {reasons.map((r) => (
                <tr key={r.key}>
                  <td>{r.label}</td>
                  <td className="num">{r.count}</td>
                  <td className="num">{pct(r.count, t.blocked)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
          {main && main.count > 0 && (
            <div className="callout">
              <b>Main root cause:</b> {main.label} — {pct(main.count, t.blocked)}% of blocked cases.
            </div>
          )}
        </div>
      </section>

      <section className="flow">
        <h2>Failed cases ({data.failed.length})</h2>
        {data.failed.length ? (
          <table>
            <thead>
              <tr>
                <th>Service</th>
                <th>ID</th>
                <th>Title</th>
                <th>Category</th>
                <th>What happened</th>
                <th>QA</th>
                <th>Bug</th>
              </tr>
            </thead>
            <tbody>
              {data.failed.map((r) => (
                <tr key={r.id}>
                  <td>{data.serviceNames[r.case.service_id] ?? ""}</td>
                  <td>{r.case.key}</td>
                  <td>{r.case.title}</td>
                  <td>{severityName[r.case.category] ?? "Not set"}</td>
                  <td>{r.remark || "—"}</td>
                  <td>{r.assigned_qa_id ? data.nameOf(r.assigned_qa_id) : "—"}</td>
                  <td>{data.bugKey(r) ?? "No bug yet"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">No failed cases in this run.</p>
        )}
      </section>

      <section>
        <h2>Sign-off</h2>
        <div className="sign">
          <div>QA lead — name, signature and date</div>
          <div>Product owner — name, signature and date</div>
        </div>
      </section>

      <div className="foot">
        <span>
          {data.projectName} · {data.moduleName} · {run.name}
        </span>
        <span>Generated {generated} · Confidential</span>
      </div>
    </div>,
    document.body
  );
}
