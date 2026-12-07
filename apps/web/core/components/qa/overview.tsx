import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { Loader } from "@plane/ui";
// local imports
import { QaCountTiles, QaEmpty, QaResultBar, QaResultLegend, QaRunPicker } from "./common";
import { qaPath } from "./constants";
import { useQaResultValues } from "./result-values";
import { QaTrackerTable } from "./tracker";
import { useQaModule } from "./module-context";
import {
  pickDefaultRun,
  useQaMembers,
  useQaPermissions,
  useQaRuns,
  useQaSummary,
  useQaTrackerMemberIds,
} from "./use-qa";

type Props = { workspaceSlug: string; projectId: string };

/** Project → QA → Overview: what the trackers and the Test Report showed, for one run, live. */
export const QaOverview = observer(function QaOverview(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { module } = useQaModule();
  const { data: runs, isLoading } = useQaRuns(workspaceSlug, projectId, module?.id);
  const [runId, setRunId] = useState<string>();
  const run = runs?.find((r) => r.id === runId) ?? pickDefaultRun(runs);
  const { data: summary, mutate: mutateSummary } = useQaSummary(workspaceSlug, projectId, run?.id);
  const { blocked: blockedValues } = useQaResultValues(workspaceSlug);
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const { isAdmin, canEdit } = useQaPermissions(workspaceSlug, projectId, "overview");
  const { canEdit: canEditRuns } = useQaPermissions(workspaceSlug, projectId, "runs");
  const qaMemberIds = useQaTrackerMemberIds(workspaceSlug, projectId);

  if (isLoading)
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="80px" />
        <Loader.Item height="240px" />
      </Loader>
    );

  if (!run)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="No test runs yet">
          Add your test cases, then start a test run to record results.{" "}
          {isAdmin && (
            <Link className="text-accent-primary" href={qaPath(workspaceSlug, projectId, "import")}>
              Import from Excel
            </Link>
          )}
          {isAdmin && canEdit && " or "}
          {canEdit && (
            <Link className="text-accent-primary" href={qaPath(workspaceSlug, projectId, "cases")}>
              add a service
            </Link>
          )}
        </QaEmpty>
      </div>
    );

  const totals = summary?.totals;
  const attention = [
    summary && summary.totals.failed > 0
      ? {
          text: `${summary.totals.failed} failed cases, ${summary.attention.failed_without_bug} without a bug`,
          href: qaPath(workspaceSlug, projectId, "defects"),
        }
      : null,
    summary && summary.attention.failed_without_evidence > 0
      ? {
          text: `${summary.attention.failed_without_evidence} failed cases with no evidence`,
          href: qaPath(workspaceSlug, projectId, "defects"),
        }
      : null,
    summary && summary.attention.services_not_started > 0
      ? {
          text: `${summary.attention.services_not_started} services not started`,
          href: qaPath(workspaceSlug, projectId, "cases"),
        }
      : null,
    summary && summary.totals.blocked > 0
      ? { text: `${summary.totals.blocked} cases blocked`, href: qaPath(workspaceSlug, projectId, "cases") }
      : null,
  ].filter((x): x is { text: string; href: string } => !!x);

  return (
    <div className="flex flex-col gap-5 px-page-x py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-13 text-secondary">
          Live: updated as results are recorded{run.build ? ` · ${run.build}` : ""}
          {run.environment ? ` · ${run.environment}` : ""}
        </div>
        <QaRunPicker runs={runs} value={run.id} onChange={setRunId} />
      </div>

      <QaCountTiles counts={totals} />
      <div className="flex flex-col gap-2">
        <QaResultBar counts={totals} className="h-3" />
        <QaResultLegend counts={totals} />
      </div>

      <QaTrackerTable
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        summary={summary}
        nameOf={nameOf}
        canEdit={canEdit && run.status !== "closed"}
        onRemarkSaved={() => void mutateSummary()}
        runId={run.id}
        canAssign={canEditRuns && run.status !== "closed"}
        memberIds={qaMemberIds}
        onAssigned={() => void mutateSummary()}
      />

      <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
        <div className="contents">
          <section className="rounded-lg border border-subtle p-4">
            <h2 className="mb-2 text-14 font-semibold text-primary">Needs attention</h2>
            {attention.length ? (
              <ul className="flex flex-col gap-2 text-13">
                {attention.map((item) => (
                  <li key={item.text}>
                    <Link className="text-primary hover:underline" href={item.href}>
                      {item.text} →
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-13 text-secondary">Nothing waiting.</p>
            )}
          </section>
          <section className="rounded-lg border border-subtle p-4">
            <h2 className="mb-2 text-14 font-semibold text-primary">Blocked by reason</h2>
            <dl className="grid grid-cols-[1fr_auto] gap-y-1.5 text-13">
              {blockedValues.map((reason) => (
                <div key={reason.key} className="contents">
                  <dt className="text-secondary">{reason.label}</dt>
                  <dd className="text-right font-medium text-primary">{totals?.blocked_reasons[reason.key] ?? 0}</dd>
                </div>
              ))}
            </dl>
          </section>
          <section className="rounded-lg border border-subtle p-4">
            <h2 className="mb-2 text-14 font-semibold text-primary">By QA</h2>
            <table className="w-full text-13">
              <thead>
                <tr className="text-left text-11 font-semibold text-tertiary">
                  <th className="py-1">QA</th>
                  <th className="py-1 text-right">Cases</th>
                  <th className="py-1 text-right">Executed</th>
                  <th className="py-1 text-right">Failed</th>
                </tr>
              </thead>
              <tbody>
                {summary?.qa.map((row) => (
                  <tr key={row.assigned_qa_id ?? "none"} className="border-t border-subtle">
                    <td className="py-1.5">{row.assigned_qa_id ? nameOf(row.assigned_qa_id) : "Not assigned"}</td>
                    <td className="py-1.5 text-right">{row.total}</td>
                    <td className="py-1.5 text-right">{row.executed_pct}%</td>
                    <td className="py-1.5 text-right text-danger-primary">{row.failed || ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      </div>
    </div>
  );
});
