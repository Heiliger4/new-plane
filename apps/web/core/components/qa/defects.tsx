import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import {
  AlertTriangle,
  CircleDot,
  ExternalLink,
  Layers,
  Paperclip,
  Play,
  Plus,
  SignalHigh,
  Trash2,
  UserCheck,
  UserPen,
  Users,
} from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaTestResult } from "@plane/types";
import { Loader } from "@plane/ui";
import { renderFormattedDate } from "@plane/utils";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { qaService } from "@/services/qa.service";
// local status pieces
import { QaStatusPill } from "./bug-status";
import { QaAppliedFilters, QaFilterMenu, passesFilters } from "./filter-menu";
import type { TQaFilterGroup, TQaFilterValue } from "./filter-menu";
import { useQaDefectStatuses, useQaOptions } from "./result-values";
import { useQaTracker } from "./tracker-context";
// local imports
import { qaPriorityIcon, qaStatusIcon } from "./icons";
import { QaEmpty, QaResultPill, QaRunPicker } from "./common";
import { useQaModule } from "./module-context";
import { qaPath } from "./constants";
import { QaOptionBadge } from "./option-badge";
import { inputClass, qaToastError } from "./helpers";
import {
  pickDefaultRun,
  qaKeys,
  useQaMembers,
  useQaPermissions,
  useQaResults,
  useQaRuns,
  useQaServices,
} from "./use-qa";

type Props = { workspaceSlug: string; projectId: string };

function Field(props: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-11 font-semibold tracking-wide text-tertiary uppercase">{props.label}</span>
      <div className="text-13 whitespace-pre-wrap text-primary">{props.children}</div>
    </div>
  );
}

/**
 * Everything about one failed case: what was tested and expected, what happened (the remark), who ran it,
 * its evidence (Jam recordings open on Jam, where the console and network logs live) and its bug.
 */
export function DefectDetail(props: {
  workspaceSlug: string;
  projectId: string;
  runId: string;
  row: TQaTestResult;
  canEdit: boolean;
  jamEnabled: boolean;
  nameOf: (id: string | null | undefined) => string;
  bugHref?: string;
  bugKey?: string;
  onChanged: () => void;
}) {
  const { workspaceSlug, projectId, runId, row, canEdit, jamEnabled, nameOf, onChanged } = props;
  const { data: testCase } = useSWR(qaKeys.case(row.case.id), () =>
    qaService.getCase(workspaceSlug, projectId, row.case.id)
  );
  const { data: evidence, mutate } = useSWR(qaKeys.evidence(runId, row.case.id), () =>
    qaService.listEvidence(workspaceSlug, projectId, runId, row.case.id)
  );
  const [url, setUrl] = useState("");
  const [adding, setAdding] = useState(false);

  const add = async () => {
    if (!url.trim()) return;
    setAdding(true);
    try {
      await qaService.addJamLink(workspaceSlug, projectId, runId, row.case.id, url.trim());
      setUrl("");
      await mutate();
      onChanged();
    } catch (error) {
      qaToastError(error, "Link not added");
    } finally {
      setAdding(false);
    }
  };

  const remove = async (id: string) => {
    try {
      await qaService.removeEvidence(workspaceSlug, projectId, runId, row.case.id, id);
      await mutate();
      onChanged();
    } catch (error) {
      qaToastError(error);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
      <div className="flex min-w-0 flex-col gap-5">
        <Field label="What happened (remark)">
          {row.remark || <span className="text-tertiary">No remark recorded.</span>}
        </Field>
        {testCase ? (
          <>
            {testCase.description && <Field label="Description">{testCase.description}</Field>}
            {testCase.precondition && <Field label="Precondition">{testCase.precondition}</Field>}
            {testCase.steps && <Field label="Steps to reproduce">{testCase.steps}</Field>}
            {testCase.expected_result && <Field label="Expected result">{testCase.expected_result}</Field>}
          </>
        ) : (
          <p className="text-12 text-tertiary">Loading the case…</p>
        )}
      </div>
      <aside className="flex flex-col gap-5">
        <div className="grid grid-cols-2 gap-x-4 gap-y-3 rounded-lg bg-layer-1 p-3 text-13">
          <div>
            <div className="text-11 text-tertiary">Result</div>
            <QaResultPill result={row.result} />
          </div>
          <div>
            <div className="text-11 text-tertiary">Category (bug severity)</div>
            {row.case.category ? (
              <QaOptionBadge kind="severity" value={row.case.category} className="font-medium text-primary" />
            ) : (
              <span className="text-warning-primary">Not set</span>
            )}
          </div>
          <div>
            <div className="text-11 text-tertiary">Assigned QA</div>
            <span className="text-primary">{row.assigned_qa_id ? nameOf(row.assigned_qa_id) : "Not assigned"}</span>
          </div>
          <div>
            <div className="text-11 text-tertiary">Recorded</div>
            <span className="text-primary">
              {row.executed_by_id ? nameOf(row.executed_by_id) : "—"}
              {row.executed_at ? ` · ${renderFormattedDate(row.executed_at)}` : ""}
            </span>
          </div>
          <div className="col-span-2">
            <div className="text-11 text-tertiary">Bug</div>
            {row.bug && props.bugHref ? (
              <Link className="font-medium text-accent-primary hover:underline" href={props.bugHref}>
                {row.bug.key} · {row.bug.title}
              </Link>
            ) : (
              <span className="text-tertiary">No bug yet</span>
            )}
          </div>
          {row.bug && (
            <>
              <div>
                <div className="text-11 text-tertiary">Reported by</div>
                <span className="text-primary">{nameOf(row.bug.reported_by_id)}</span>
              </div>
              <div>
                <div className="text-11 text-tertiary">Assigned to</div>
                <span className="text-primary">
                  {row.bug.assignee_ids.length ? row.bug.assignee_ids.map((id) => nameOf(id)).join(", ") : "No one yet"}
                </span>
              </div>
              <div>
                <div className="text-11 text-tertiary">Priority</div>
                <QaOptionBadge kind="priority" value={row.bug.priority} className="text-primary" />
              </div>
              <div>
                <div className="text-11 text-tertiary">Severity</div>
                <QaOptionBadge kind="severity" value={row.bug.severity} className="text-primary" />
              </div>
            </>
          )}
        </div>

        <div className="flex flex-col gap-2">
          <span className="text-11 font-semibold tracking-wide text-tertiary uppercase">Evidence</span>
          {evidence?.length ? (
            evidence.map((item) => (
              <div key={item.id} className="overflow-hidden rounded-lg border border-subtle">
                <a
                  href={item.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex aspect-video items-center justify-center bg-layer-2 text-secondary hover:text-primary"
                  aria-label="Open the Jam recording"
                >
                  <span className="flex flex-col items-center gap-1.5 text-12">
                    <Play className="h-8 w-8" />
                    Open the recording on Jam
                  </span>
                </a>
                <div className="flex items-center gap-2 px-3 py-2 text-12">
                  <span className="min-w-0 flex-1 truncate text-secondary">{item.caption || item.url}</span>
                  <a href={item.url} target="_blank" rel="noopener noreferrer" aria-label="Open in a new tab">
                    <ExternalLink className="h-3.5 w-3.5 text-tertiary" />
                  </a>
                  {canEdit && (
                    <button
                      type="button"
                      aria-label="Remove evidence"
                      className="text-tertiary hover:text-danger-primary"
                      onClick={() => void remove(item.id)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))
          ) : (
            <p className="text-12 text-tertiary">No evidence yet.</p>
          )}
          {canEdit && jamEnabled && (
            <div className="flex gap-2">
              <input
                className={inputClass}
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="Add a Jam link: https://jam.dev/c/…"
                aria-label="Jam recording link"
              />
              <Button variant="secondary" size="sm" loading={adding} onClick={() => void add()}>
                Add
              </Button>
            </div>
          )}
          <p className="text-11 text-tertiary">The console and network logs stay in Jam.</p>
        </div>
      </aside>
    </div>
  );
}

/** Project → QA → Defects: the failed cases of a run, and the defects found outside the test cases. */
export const QaDefects = observer(function QaDefects(props: Props) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "issues");
  const { nameOf, members } = useQaMembers(workspaceSlug, projectId);
  const { module } = useQaModule();
  const { tracker } = useQaTracker();
  // a tracker without test cases lists all its issues; QA lists the ones found outside the test cases
  const issuesOnly = !tracker?.has_test_cases;
  const { data: runs, isLoading: runsLoading } = useQaRuns(
    workspaceSlug,
    projectId,
    issuesOnly ? undefined : module?.id
  );
  const [runId, setRunId] = useState<string>();
  const run = runs?.find((r) => r.id === runId) ?? pickDefaultRun(runs);
  const { data: services } = useQaServices(workspaceSlug, projectId, issuesOnly ? undefined : module?.id);
  const { data: failed, isLoading } = useQaResults(workspaceSlug, projectId, run?.id, { result: "failed" });
  const { data: outside } = useSWR(issuesOnly ? "QA_BUGS_ALL" : module ? `QA_BUGS_OUTSIDE_${module.id}` : null, () =>
    issuesOnly
      ? qaService.listBugs(workspaceSlug, projectId)
      : qaService.listBugs(workspaceSlug, projectId, module!.id, "exploratory")
  );
  const [filters, setFilters] = useState<TQaFilterValue>({});
  const { options: severities } = useQaOptions("severity", workspaceSlug);
  const { options: priorities } = useQaOptions("priority", workspaceSlug);
  const { data: statuses = [] } = useQaDefectStatuses(workspaceSlug);

  const serviceName = (id: string) => services?.find((s) => s.id === id)?.name ?? "";
  const people = [{ value: "none", label: "No one" }, ...members.map((m) => ({ value: m.id, label: m.name }))];
  const filterGroups: TQaFilterGroup[] = [
    {
      key: "status",
      label: "Status",
      icon: CircleDot,
      options: [
        { value: "none", label: "No bug yet" },
        ...statuses.map((st) => ({ value: st.id, label: st.name, icon: qaStatusIcon(st.kind, st.color) })),
      ],
    },
    {
      key: "severity",
      label: "Severity",
      icon: AlertTriangle,
      options: [
        { value: "none", label: "Not set" },
        ...severities.map((o) => ({ value: o.key, label: o.name, color: o.color })),
      ],
    },
    {
      key: "priority",
      label: "Priority",
      icon: SignalHigh,
      options: [
        { value: "none", label: "Not set" },
        ...priorities.map((o) => ({ value: o.key, label: o.name, icon: qaPriorityIcon(o.issue_priority) })),
      ],
    },
    {
      key: "service",
      label: "Service",
      icon: Layers,
      options: (services ?? []).map((sv) => ({ value: sv.id, label: sv.name })),
    },
    { key: "qa", label: "Assigned QA", icon: UserCheck, options: people },
    { key: "reporter", label: "Reported by", icon: UserPen, options: people },
    { key: "assignee", label: "Assigned to", icon: Users, options: people },
    {
      key: "evidence",
      label: "Evidence",
      icon: Paperclip,
      options: [
        { value: "yes", label: "Has evidence" },
        { value: "none", label: "No evidence" },
      ],
    },
  ]; // fmt: skip
  const rows = (failed ?? []).filter((r) =>
    passesFilters(filters, {
      status: r.bug?.status?.id,
      severity: r.case.category,
      priority: r.bug?.priority,
      service: r.case.service_id,
      qa: r.assigned_qa_id ?? undefined,
      reporter: r.bug?.reported_by_id ?? undefined,
      assignee: r.bug?.assignee_ids ?? [],
      evidence: r.evidence_count ? "yes" : undefined,
    })
  );
  // the same filters on the defects found outside the test cases (they have no assigned QA or evidence count)
  const outsideRows = (outside ?? []).filter((bug) =>
    passesFilters(filters, {
      status: bug.status?.id,
      severity: bug.severity,
      priority: bug.priority,
      service: bug.service_id ?? undefined,
      reporter: bug.reported_by_id ?? undefined,
      assignee: bug.assignee_ids,
    })
  );
  const openCase = (row: TQaTestResult) =>
    router.push(qaPath(workspaceSlug, projectId, `defects/${row.run_id}/${row.case.id}`));

  if (runsLoading || isLoading)
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="300px" />
      </Loader>
    );

  return (
    <div className="flex flex-col gap-6 px-page-x py-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-14 font-semibold text-primary">
          {issuesOnly
            ? `${tracker?.name ?? ""} issues`
            : run
              ? `${failed?.length ?? 0} failed cases in ${run.name}${rows.length !== (failed?.length ?? 0) ? ` · ${rows.length} shown` : ""}`
              : "Defects"}
        </h2>
        <div className="flex flex-wrap items-center gap-3">
          <QaFilterMenu groups={filterGroups} value={filters} onChange={setFilters} />
          {run && !issuesOnly && <QaRunPicker runs={runs} value={run.id} onChange={setRunId} />}
          {canEdit && (module || issuesOnly) && (
            <Button
              variant="primary"
              prependIcon={<Plus className="h-3.5 w-3.5" />}
              onClick={() => router.push(qaPath(workspaceSlug, projectId, "defects/new"))}
            >
              {issuesOnly ? "Report an issue" : "Report a defect"}
            </Button>
          )}
        </div>
      </div>

      <QaAppliedFilters groups={filterGroups} value={filters} onChange={setFilters} />
      {issuesOnly ? null : run ? (
        <section className="flex flex-col gap-3" aria-label="Failed cases">
          <div className="overflow-x-auto rounded-lg border border-subtle">
            <table className="w-full min-w-[960px] border-collapse text-13">
              <thead>
                <tr className="bg-layer-1 text-left text-11 font-semibold text-tertiary">
                  <th className="px-3 py-2">Service</th>
                  <th className="px-3 py-2">ID</th>
                  <th className="px-3 py-2">Title</th>
                  <th className="px-3 py-2">Category</th>
                  <th className="px-3 py-2">Assigned QA</th>
                  <th className="px-3 py-2">Evidence</th>
                  <th className="px-3 py-2">Bug</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Reported by</th>
                  <th className="px-3 py-2">Assigned to</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr
                    key={row.id}
                    onClick={() => openCase(row)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        openCase(row);
                      }
                    }}
                    tabIndex={0}
                    aria-label={`Open ${row.case.key} ${row.case.title}`}
                    className="cursor-pointer border-t border-subtle hover:bg-layer-transparent-hover focus:bg-layer-transparent-hover focus:outline-none"
                  >
                    <td className="px-3 py-2 text-secondary">{serviceName(row.case.service_id)}</td>
                    <td className="px-3 py-2 text-12 whitespace-nowrap text-tertiary">{row.case.key}</td>
                    <td className="px-3 py-2 text-primary">{row.case.title}</td>
                    <td className="px-3 py-2 text-12">
                      {row.case.category ? (
                        <QaOptionBadge kind="severity" value={row.case.category} />
                      ) : (
                        <span className="text-warning-primary">Not set</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-12 text-secondary">
                      {row.assigned_qa_id ? (
                        nameOf(row.assigned_qa_id)
                      ) : (
                        <span className="text-warning-primary">Not matched</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-12 text-secondary">{row.evidence_count || "—"}</td>
                    <td className="px-3 py-2 text-12">
                      {row.bug ? (
                        <span className="font-medium text-accent-primary">{row.bug.key}</span>
                      ) : (
                        <span className="text-tertiary">No bug yet</span>
                      )}
                    </td>
                    <td className="px-3 py-2">
                      <QaStatusPill status={row.bug?.status} />
                    </td>
                    <td className="px-3 py-2 text-12 text-secondary">
                      {row.bug ? nameOf(row.bug.reported_by_id) : "—"}
                    </td>
                    <td className="px-3 py-2 text-12 text-secondary">
                      {row.bug?.assignee_ids.length ? row.bug.assignee_ids.map((id) => nameOf(id)).join(", ") : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!rows.length && <p className="p-6 text-center text-13 text-tertiary">No failed cases here.</p>}
          </div>
        </section>
      ) : (
        <QaEmpty title="No test runs yet">Failed cases show here once a run has results.</QaEmpty>
      )}

      <section className="flex flex-col gap-3" aria-label="Found outside the test cases">
        {!issuesOnly && (
          <div>
            <h2 className="text-14 font-semibold text-primary">Found outside the test cases ({outsideRows.length})</h2>
            <p className="text-12 text-tertiary">
              Defects seen while exploring or testing something else, with no test case.
            </p>
          </div>
        )}
        {outsideRows.length ? (
          <div className="overflow-x-auto rounded-lg border border-subtle">
            <table className="w-full min-w-[960px] border-collapse text-13">
              <thead>
                <tr className="bg-layer-1 text-left text-11 font-semibold text-tertiary">
                  <th className="px-3 py-2">Bug</th>
                  <th className="px-3 py-2">Title</th>
                  <th className="px-3 py-2">Service</th>
                  <th className="px-3 py-2">Severity</th>
                  <th className="px-3 py-2">Priority</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Reported by</th>
                  <th className="px-3 py-2">Assigned to</th>
                </tr>
              </thead>
              <tbody>
                {outsideRows.map((bug) => {
                  const open = () => router.push(qaPath(workspaceSlug, projectId, `defects/bugs/${bug.id}`));
                  return (
                    <tr
                      key={bug.id}
                      onClick={open}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          open();
                        }
                      }}
                      tabIndex={0}
                      aria-label={`Open ${bug.key} ${bug.title}`}
                      className="cursor-pointer border-t border-subtle hover:bg-layer-transparent-hover focus:bg-layer-transparent-hover focus:outline-none"
                    >
                      <td className="px-3 py-2 text-12 font-medium whitespace-nowrap text-accent-primary">{bug.key}</td>
                      <td className="px-3 py-2 text-primary">{bug.title}</td>
                      <td className="px-3 py-2 text-secondary">{bug.service_name || "—"}</td>
                      <td className="px-3 py-2 text-12">
                        {bug.severity ? (
                          <QaOptionBadge kind="severity" value={bug.severity} />
                        ) : (
                          <span className="text-tertiary">Not set</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-12">
                        <QaOptionBadge kind="priority" value={bug.priority} />
                      </td>
                      <td className="px-3 py-2">
                        <QaStatusPill status={bug.status} />
                      </td>
                      <td className="px-3 py-2 text-12 text-secondary">{nameOf(bug.reported_by_id)}</td>
                      <td className="px-3 py-2 text-12 text-secondary">
                        {bug.assignee_ids.length ? bug.assignee_ids.map((id) => nameOf(id)).join(", ") : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="rounded-lg border border-dashed border-subtle p-4 text-center text-13 text-tertiary">
            {issuesOnly
              ? "No issues yet. Use Report an issue to add one."
              : "None yet. Use Report a defect for something found outside the test cases."}
          </p>
        )}
      </section>
    </div>
  );
});
