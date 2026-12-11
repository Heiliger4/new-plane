import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
import {
  AlertTriangle,
  Bug,
  X,
  CircleDot,
  ExternalLink,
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
import type { TQaBug, TQaTestResult } from "@plane/types";
import { Loader } from "@plane/ui";
import { cn, getFileURL, renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { qaService } from "@/services/qa.service";
// the defects raised from one work item
import { workItemDefectsKey } from "./work-item-defects";
// local status pieces
import { QaStatusPill } from "./bug-status";
import { QaImageViewer } from "./image-viewer";
import { QaAppliedFilters, QaFilterMenu, passesFilters } from "./filter-menu";
import type { TQaFilterGroup, TQaFilterValue } from "./filter-menu";
import { useQaDefectStatuses, useQaOptions } from "./result-values";
import { useQaTracker } from "./tracker-context";
import { QaHelpdeskTickets } from "./helpdesk/tickets";
// local imports
import { qaPriorityIcon, qaStatusIcon } from "./icons";
import { QaResultPill, QaRunPicker } from "./common";
import { useQaModule } from "./module-context";
import { qaPath } from "./constants";
import { QaOptionBadge } from "./option-badge";
import { inputClass, qaToastError } from "./helpers";
import { pickDefaultRun, qaKeys, useQaMembers, useQaPermissions, useQaResults, useQaRuns } from "./use-qa";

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
  const [viewing, setViewing] = useState<number | null>(null);
  const images = (evidence ?? []).filter((e) => e.image_url);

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
                {item.image_url ? (
                  <button
                    type="button"
                    className="block aspect-video w-full cursor-zoom-in bg-layer-2"
                    aria-label={`Open ${item.caption || "image"}`}
                    onClick={() => setViewing(images.indexOf(item))}
                  >
                    <img src={getFileURL(item.image_url)} alt={item.caption} className="h-full w-full object-contain" />
                  </button>
                ) : (
                  <a
                    href={item.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex aspect-video w-full items-center justify-center bg-layer-2 text-secondary hover:text-primary"
                    aria-label="Open the video in a new tab"
                  >
                    <span className="flex flex-col items-center gap-1.5 text-12">
                      <Play className="h-8 w-8" />
                      Play
                    </span>
                  </a>
                )}
                <div className="flex items-center gap-2 px-3 py-2 text-12">
                  <span className="min-w-0 flex-1 truncate text-secondary">{item.caption || item.url}</span>
                  {!item.image_url && (
                    <a href={item.url} target="_blank" rel="noopener noreferrer" aria-label="Open in a new tab">
                      <ExternalLink className="h-3.5 w-3.5 text-tertiary" />
                    </a>
                  )}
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
                placeholder="Add a video link: https://…"
                aria-label="Video link"
              />
              <Button variant="secondary" size="sm" loading={adding} onClick={() => void add()}>
                Add
              </Button>
            </div>
          )}
          <QaImageViewer
            images={images.map((i) => ({ src: getFileURL(i.image_url!) ?? "", name: i.caption }))}
            index={viewing}
            onChange={setViewing}
          />
        </div>
      </aside>
    </div>
  );
}

/** The fields the filters read, on a failed case and on a defect. */
const failedFields = (r: TQaTestResult) => ({
  status: r.bug?.status?.id,
  severity: r.case.category,
  priority: r.bug?.priority,
  service: r.case.service_id,
  qa: r.assigned_qa_id ?? undefined,
  reporter: r.bug?.reported_by_id ?? undefined,
  assignee: r.bug?.assignee_ids ?? [],
  evidence: r.evidence_count ? "yes" : undefined,
});
const outsideFields = (bug: TQaBug) => ({
  status: bug.status?.id,
  severity: bug.severity,
  priority: bug.priority,
  service: bug.service_id ?? undefined,
  reporter: bug.reported_by_id ?? undefined,
  assignee: bug.assignee_ids,
});

type TDefectsTab = "failed" | "outside";

/** A list row: opens on click or Enter. */
function Row(props: { label: string; onOpen: () => void; children: React.ReactNode }) {
  return (
    <div
      // oxlint-disable-next-line jsx-a11y/prefer-tag-over-role -- a row with a button inside it, so not an <a>
      role="link"
      tabIndex={0}
      aria-label={props.label}
      onClick={props.onOpen}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          props.onOpen();
        }
      }}
      className="group flex min-h-11 cursor-pointer items-center gap-3 border-b border-subtle px-4 py-2 text-13 last:border-b-0 hover:bg-layer-transparent-hover focus:bg-layer-transparent-hover focus:outline-none"
    >
      {props.children}
    </div>
  );
}

function Tab(props: { active: boolean; label: string; count: number; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={props.active}
      onClick={props.onClick}
      className={cn(
        "-mb-px flex items-center gap-1.5 border-b-2 px-1 py-2 text-13 font-medium",
        props.active ? "border-accent-primary text-primary" : "border-transparent text-tertiary hover:text-secondary"
      )}
    >
      {props.label}
      <span
        className={cn(
          "rounded-sm px-1.5 text-11",
          props.active ? "bg-accent-primary/10 text-accent-primary" : "bg-layer-1 text-tertiary"
        )}
      >
        {props.count}
      </span>
    </button>
  );
}

function People(props: { ids: string[] }) {
  if (!props.ids.length) return <span className="w-6 text-center text-tertiary">—</span>;
  return <ButtonAvatars showTooltip userIds={props.ids} size="md" />;
}

/** The column names above a list's rows: the same widths as its cells. */
function HeaderRow(props: { children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-3 border-b border-subtle bg-layer-1 px-4 py-1.5 text-11 font-medium text-tertiary">
      {props.children}
    </div>
  );
}

/** Project → Issue tracker → Issues: a help desk lists its tickets; other trackers their defects. */
export const QaDefects = observer(function QaDefects(props: Props) {
  const { tracker } = useQaTracker();
  const workItemId = useSearchParams()?.get("work_item");
  if (tracker?.is_helpdesk && !workItemId) return <QaHelpdeskTickets {...props} />;
  return <QaDefectsList {...props} />;
});

/** Project → QA → Defects: the failed cases of a run, and the defects found outside the test cases. */
const QaDefectsList = observer(function QaDefectsList(props: Props) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "issues");
  const { members } = useQaMembers(workspaceSlug, projectId);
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
  const { data: failed, isLoading } = useQaResults(workspaceSlug, projectId, run?.id, { result: "failed" });
  const { data: outside } = useSWR(issuesOnly ? "QA_BUGS_ALL" : module ? `QA_BUGS_OUTSIDE_${module.id}` : null, () =>
    issuesOnly
      ? qaService.listBugs(workspaceSlug, projectId)
      : qaService.listBugs(workspaceSlug, projectId, module!.id, "exploratory")
  );
  // ?work_item=… (from a work item's defect count): only the defects raised from that work item, in every tracker
  const workItemId = useSearchParams()?.get("work_item") ?? undefined;
  const { data: workItemDefects } = useSWR(workItemId ? workItemDefectsKey(workItemId) : null, () =>
    qaService.listWorkItemDefects(workspaceSlug, projectId, workItemId!)
  );
  const [chosenTab, setTab] = useState<TDefectsTab>();
  const tab: TDefectsTab = issuesOnly || workItemId ? "outside" : (chosenTab ?? (run ? "failed" : "outside"));
  const [filters, setFilters] = useState<TQaFilterValue>({});
  const { options: severities } = useQaOptions("severity", workspaceSlug);
  const { options: priorities } = useQaOptions("priority", workspaceSlug);
  const { data: statuses = [] } = useQaDefectStatuses(workspaceSlug);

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
  const rows = (failed ?? []).filter((r) => passesFilters(filters, failedFields(r)));
  const outsideRows = ((workItemId ? workItemDefects : outside) ?? []).filter((bug) =>
    passesFilters(filters, outsideFields(bug))
  );
  const workItemKey = workItemDefects?.find((bug) => bug.source_issue)?.source_issue?.key ?? "Work item";
  const openCase = (row: TQaTestResult) =>
    router.push(qaPath(workspaceSlug, projectId, `defects/${row.run_id}/${row.case.id}`));
  const openBug = (bugId: string) => router.push(qaPath(workspaceSlug, projectId, `defects/bugs/${bugId}`));

  if (runsLoading || isLoading)
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="300px" />
      </Loader>
    );

  return (
    <div className="flex flex-col gap-4 px-page-x py-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-subtle">
        <div className="flex items-center gap-5">
          {workItemId ? (
            <span className="flex items-center gap-2 py-2">
              <span className="flex items-center gap-1.5 rounded-md border border-subtle py-0.5 pr-1 pl-2 text-12 text-primary">
                <Bug className="size-3.5 text-danger-primary" />
                {workItemKey}
                <span className="text-tertiary tabular-nums">{outsideRows.length}</span>
                <Link
                  href={qaPath(workspaceSlug, projectId, "defects")}
                  aria-label="Clear"
                  className="rounded-sm p-0.5 text-tertiary hover:bg-layer-transparent-hover hover:text-primary"
                >
                  <X className="size-3" />
                </Link>
              </span>
            </span>
          ) : issuesOnly ? (
            <span className="py-2 text-13 font-medium text-primary">{tracker?.name ?? "Issues"}</span>
          ) : (
            <>
              <Tab
                active={tab === "failed"}
                label="Failed cases"
                count={rows.length}
                onClick={() => setTab("failed")}
              />
              <Tab
                active={tab === "outside"}
                label="Exploratory"
                count={outsideRows.length}
                onClick={() => setTab("outside")}
              />
            </>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2 pb-2">
          {tab === "failed" && run && <QaRunPicker runs={runs} value={run.id} onChange={setRunId} />}
          <QaFilterMenu groups={filterGroups} value={filters} onChange={setFilters} />
          {canEdit && !workItemId && (module || issuesOnly) && (
            <Button
              variant="primary"
              prependIcon={<Plus className="h-3.5 w-3.5" />}
              onClick={() => router.push(qaPath(workspaceSlug, projectId, "defects/new"))}
            >
              {issuesOnly ? "Issue" : "Defect"}
            </Button>
          )}
        </div>
      </div>

      <QaAppliedFilters groups={filterGroups} value={filters} onChange={setFilters} />

      <div className="overflow-hidden rounded-lg border border-subtle">
        {tab === "failed" ? (
          !run ? (
            <p className="p-8 text-center text-13 text-tertiary">No test runs</p>
          ) : rows.length ? (
            <>
              <HeaderRow>
                <span className="w-14 flex-shrink-0">Case</span>
                <span className="min-w-0 flex-1">Title</span>
                <span className="hidden w-24 md:block">Severity</span>
                <span className="hidden w-10 md:block">Proof</span>
                <span className="w-8 text-center">QA</span>
                <span className="w-44 text-right">Defect</span>
              </HeaderRow>
              {rows.map((row) => (
                <Row key={row.id} label={`${row.case.key} ${row.case.title}`} onOpen={() => openCase(row)}>
                  <span className="w-14 flex-shrink-0 text-12 text-tertiary">{row.case.key}</span>
                  <span className="min-w-0 flex-1 truncate text-primary">{row.case.title}</span>
                  <span className="hidden w-24 text-12 md:block">
                    <QaOptionBadge kind="severity" value={row.case.category} />
                  </span>
                  <span
                    className="hidden w-10 items-center gap-1 text-12 text-tertiary md:flex"
                    title={`${row.evidence_count} evidence`}
                  >
                    <Paperclip className="size-3.5" />
                    {row.evidence_count}
                  </span>
                  <span className="flex w-8 justify-center">
                    <People ids={row.assigned_qa_id ? [row.assigned_qa_id] : []} />
                  </span>
                  <span className="flex w-44 justify-end">
                    {row.bug ? (
                      <span className="flex items-center gap-2">
                        <span className="text-12 font-medium text-accent-primary">{row.bug.key}</span>
                        <QaStatusPill status={row.bug.status} />
                      </span>
                    ) : canEdit ? (
                      <Button
                        variant="secondary"
                        size="sm"
                        prependIcon={<Plus className="size-3" />}
                        onClick={(e) => {
                          e.stopPropagation();
                          router.push(
                            qaPath(workspaceSlug, projectId, `defects/new?run=${row.run_id}&case=${row.case.id}`)
                          );
                        }}
                      >
                        Bug
                      </Button>
                    ) : (
                      <span className="text-tertiary">—</span>
                    )}
                  </span>
                </Row>
              ))}
            </>
          ) : (
            <p className="p-8 text-center text-13 text-tertiary">No failed cases</p>
          )
        ) : outsideRows.length ? (
          <>
            <HeaderRow>
              <span className="w-14 flex-shrink-0">ID</span>
              <span className="min-w-0 flex-1">Title</span>
              <span className="hidden w-24 md:block">Severity</span>
              <span className="hidden w-24 md:block">Priority</span>
              <span className="w-36">Status</span>
              <span className="w-16 text-right">Assignee</span>
              <span className="w-16 text-right">Author</span>
            </HeaderRow>
            {outsideRows.map((bug) => (
              <Row key={bug.id} label={`${bug.key} ${bug.title}`} onOpen={() => openBug(bug.id)}>
                <span className="w-14 flex-shrink-0 text-12 font-medium text-accent-primary">{bug.key}</span>
                <span className="min-w-0 flex-1 truncate text-primary">{bug.title}</span>
                <span className="hidden w-24 text-12 md:block">
                  <QaOptionBadge kind="severity" value={bug.severity} />
                </span>
                <span className="hidden w-24 text-12 md:block">
                  <QaOptionBadge kind="priority" value={bug.priority} />
                </span>
                <span className="flex w-36">
                  <QaStatusPill status={bug.status} />
                </span>
                <span className="flex w-16 justify-end">
                  <People ids={bug.assignee_ids} />
                </span>
                <span className="flex w-16 justify-end">
                  <People ids={bug.reported_by_id ? [bug.reported_by_id] : []} />
                </span>
              </Row>
            ))}
          </>
        ) : (
          <p className="p-8 text-center text-13 text-tertiary">No defects</p>
        )}
      </div>
    </div>
  );
});
