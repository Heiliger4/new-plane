import { useEffect, useState } from "react";
import Link from "next/link";
import useSWR from "swr";
import {
  Bot,
  Bug,
  CircleCheck,
  ExternalLink,
  Flame,
  Footprints,
  Hand,
  ListChecks,
  Lock,
  Pencil,
  Trash2,
} from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaCategory, TQaEvidence, TQaResult, TQaTestCase, TQaTestResult, TQaTestRun } from "@plane/types";
import { cn, renderFormattedDate } from "@plane/utils";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaSelect } from "./select";
import { qaPath } from "./constants";
import { QaOptionBadge } from "./option-badge";
import { resultClass, useQaOptions, useQaResultValues } from "./result-values";
import { inputClass, labelClass, qaToastError } from "./helpers";
import { useGlobalTeams } from "@/components/project-teamspaces/global/use-global-teams";
import { useQaTrackerOptional } from "./tracker-context";
import { QaEvidenceList } from "./evidence-list";
import { QaImagePaste } from "./image-paste";
import { qaKeys, useQaMembers, useQaSettings } from "./use-qa";

type Props = {
  workspaceSlug: string;
  projectId: string;
  caseId: string;
  run: TQaTestRun | undefined;
  row: TQaTestResult | undefined;
  canEdit: boolean;
  jamEnabled: boolean;
  onRecord: (caseId: string, data: { result?: TQaResult; remark?: string }) => Promise<void>;
  onCaseChanged: () => void;
  onEdit: (testCase: TQaTestCase) => void;
  onDelete: (testCase: TQaTestCase) => void;
  onPrev?: () => void;
  onNext?: () => void;
  /** "panel": beside a list; "page": the case's own page (two columns, the page brings its own previous / next) */
  variant?: "panel" | "page";
};

function Block(props: { label: string; text?: string; large?: boolean }) {
  if (!props.text) return null;
  return (
    <div>
      <div
        className={cn(
          "mb-1 font-semibold tracking-wide text-tertiary uppercase",
          props.large ? "mb-1.5 text-12" : "text-11"
        )}
      >
        {props.label}
      </div>
      <p className={cn("whitespace-pre-wrap text-primary", props.large ? "text-15 leading-relaxed" : "text-13")}>
        {props.text}
      </p>
    </div>
  );
}

/** Steps written one per line ("1. Open the app"), as a numbered list. */
function Steps(props: { text: string }) {
  const steps = props.text
    .split("\n")
    .map((line) => line.replace(/^\s*(\d+[.)]|[-*•])\s*/, "").trim())
    .filter(Boolean)
    .map((text, index) => ({ number: index + 1, text, id: `${index + 1}. ${text}` }));
  return (
    <ol className="flex flex-col gap-2.5">
      {steps.map((step) => (
        <li key={step.id} className="flex gap-3">
          <span className="grid h-6 w-6 flex-shrink-0 place-items-center rounded-full bg-layer-2 text-11 font-semibold text-secondary">
            {step.number}
          </span>
          <span className="pt-0.5 text-14 leading-relaxed text-primary">{step.text}</span>
        </li>
      ))}
    </ol>
  );
}

function PageSection(props: { label: string; icon: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={cn("rounded-lg border border-subtle p-4", props.className)}>
      <h3 className="mb-3 flex items-center gap-2 text-12 font-semibold tracking-wide text-tertiary uppercase">
        {props.icon}
        {props.label}
      </h3>
      {props.children}
    </section>
  );
}

/**
 * The case's state in the run at a glance, for whoever reads it (a developer fixing it, a lead): the result, who
 * tested it and when, the assigned QA, the issue raised from it, the remark and the evidence.
 */
function ResultCard(props: {
  workspaceSlug: string;
  projectId: string;
  caseId: string;
  run: TQaTestRun;
  row: TQaTestResult;
  label: string;
  tone: string;
  evidence: TQaEvidence[] | undefined;
}) {
  const { workspaceSlug, projectId, caseId, run, row, label, tone, evidence } = props;
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  // who it is assigned to, under their teamspace's name (the one tied to the tracker, else their own)
  const tracker = useQaTrackerOptional()?.tracker;
  const { teams } = useGlobalTeams(workspaceSlug);
  const qaTeam = row.assigned_qa_id
    ? (teams.find((t) => tracker?.team_ids.includes(t.id) && t.member_ids.includes(row.assigned_qa_id!)) ??
      teams.find((t) => t.member_ids.includes(row.assigned_qa_id!)))
    : undefined;
  const facts = [
    {
      label: qaTeam ? `Assigned · ${qaTeam.name}` : "Assigned",
      value: row.assigned_qa_id ? nameOf(row.assigned_qa_id) : "No one",
    },
    { label: "Tested", value: row.executed_at ? renderFormattedDate(row.executed_at) : "Not yet" },
  ];
  return (
    <section className="overflow-hidden rounded-lg border border-subtle">
      <div className="flex items-center justify-between gap-2 border-b border-subtle bg-layer-1 px-4 py-2.5">
        <span className="truncate text-12 font-medium text-secondary">{run.name}</span>
        {run.status === "closed" && (
          <span className="flex items-center gap-1 text-11 text-tertiary">
            <Lock className="h-3 w-3" /> Closed
          </span>
        )}
      </div>
      <div className="flex flex-col gap-3 p-4">
        <span
          className={cn(
            "text-15 block rounded-md px-3 py-2 text-center font-semibold",
            tone || "bg-layer-2 text-secondary"
          )}
        >
          {label}
        </span>
        <dl className="flex flex-col gap-1.5 text-13">
          {facts.map((fact) => (
            <div key={fact.label} className="flex justify-between gap-3">
              <dt className="text-tertiary">{fact.label}</dt>
              <dd className="truncate text-right text-primary">{fact.value}</dd>
            </div>
          ))}
        </dl>
        {row.bug && (
          <Link
            href={qaPath(workspaceSlug, projectId, `defects/${run.id}/${caseId}`)}
            className="flex items-center gap-2 rounded-md border border-subtle px-3 py-2 text-13 hover:bg-layer-1"
          >
            <Bug className="h-3.5 w-3.5 flex-shrink-0 text-danger-primary" />
            <span className="font-semibold text-primary">{row.bug.key}</span>
            {row.bug.status && (
              <span className="flex min-w-0 items-center gap-1 text-12 text-secondary">
                <span
                  className="h-2 w-2 flex-shrink-0 rounded-full"
                  style={{ backgroundColor: row.bug.status.color }}
                />
                <span className="truncate">{row.bug.status.name}</span>
              </span>
            )}
            <ExternalLink className="ml-auto h-3 w-3 flex-shrink-0 text-tertiary" />
          </Link>
        )}
        {row.remark && (
          <div className="rounded-md bg-layer-1 px-3 py-2">
            <div className="mb-0.5 text-11 text-tertiary">Remark</div>
            <p className="text-13 whitespace-pre-wrap text-primary">{row.remark}</p>
          </div>
        )}
        {!!evidence?.length && (
          <div className="flex flex-col gap-1.5">
            <div className="text-11 text-tertiary">Evidence</div>
            <QaEvidenceList evidence={evidence} />
          </div>
        )}
      </div>
    </section>
  );
}

const RESULT_GROUPS: { key: string; label: string; kinds: string[] }[] = [
  { key: "passed", label: "Passed", kinds: ["passed"] },
  { key: "failed", label: "Failed", kinds: ["failed"] },
  { key: "blocked", label: "Blocked", kinds: ["blocked"] },
  { key: "other", label: "Other", kinds: ["executed", "not_run"] },
];

/** The right-hand panel of Test cases: the case, and its result in the chosen run. */
export function QaCasePanel(props: Props) {
  const { workspaceSlug, projectId, caseId, run, row, canEdit, jamEnabled, onRecord, onCaseChanged } = props;
  const isPage = props.variant === "page";
  const { data: testCase, mutate: mutateCase } = useSWR(qaKeys.case(caseId), () =>
    qaService.getCase(workspaceSlug, projectId, caseId)
  );
  const { values: resultValues, byKey, isFailed } = useQaResultValues(workspaceSlug);
  const { options: severities } = useQaOptions("severity", workspaceSlug);
  const { data: qaSettings } = useQaSettings(workspaceSlug, projectId);
  const { data: evidence, mutate: mutateEvidence } = useSWR(
    run && row && isFailed(row.result) ? qaKeys.evidence(run.id, caseId) : null,
    () => qaService.listEvidence(workspaceSlug, projectId, run!.id, caseId)
  );
  const [remark, setRemark] = useState(row?.remark ?? "");
  const [jamUrl, setJamUrl] = useState("");
  const [addingJam, setAddingJam] = useState(false);
  useEffect(() => setRemark(row?.remark ?? ""), [row?.id, row?.remark]);

  const canRecord = canEdit && !!run && run.status !== "closed" && !!row;
  const result = row?.result ?? "not_executed";
  const resultValue = byKey[result];
  const blockedReason =
    resultValue?.counts_as === "blocked" ? { label: resultValue.description || resultValue.label } : undefined;

  const setCategory = async (category: TQaCategory) => {
    if (!testCase) return;
    try {
      await qaService.updateCase(workspaceSlug, projectId, testCase.id, { category });
      await mutateCase();
      onCaseChanged();
    } catch (error) {
      qaToastError(error);
    }
  };

  const addJam = async () => {
    if (!run || !jamUrl.trim()) return;
    setAddingJam(true);
    try {
      await qaService.addJamLink(workspaceSlug, projectId, run.id, caseId, jamUrl.trim());
      setJamUrl("");
      await mutateEvidence();
      onCaseChanged();
    } catch (error) {
      qaToastError(error, "Link not added");
    } finally {
      setAddingJam(false);
    }
  };

  const removeEvidence = async (evidenceId: string) => {
    if (!run) return;
    try {
      await qaService.removeEvidence(workspaceSlug, projectId, run.id, caseId, evidenceId);
      await mutateEvidence();
      onCaseChanged();
    } catch (error) {
      qaToastError(error);
    }
  };

  if (!testCase) return <div className="p-4 text-13 text-tertiary">Loading…</div>;

  const chips = (
    <div className="flex flex-wrap items-center gap-1.5">
      {testCase.category && (
        <span className="flex items-center rounded-full border border-subtle px-2 py-0.5 text-11">
          <QaOptionBadge kind="severity" value={testCase.category} />
        </span>
      )}
      <span className="flex items-center gap-1 rounded-full border border-subtle px-2 py-0.5 text-11 text-secondary">
        {testCase.automation ? <Bot className="h-3 w-3" /> : <Hand className="h-3 w-3" />}
        {testCase.automation ? "Automated" : "Manual"}
      </span>
      {testCase.is_smoke && (
        <span className="flex items-center gap-1 rounded-full border border-subtle px-2 py-0.5 text-11 text-secondary">
          <Flame className="h-3 w-3" />
          Smoke
        </span>
      )}
    </div>
  );
  const actions = canEdit && (
    <div className="flex gap-1">
      <button
        type="button"
        className="grid h-8 w-8 place-items-center rounded-md border border-subtle text-tertiary hover:bg-layer-1 hover:text-primary"
        aria-label="Edit test case"
        title="Edit"
        onClick={() => props.onEdit(testCase)}
      >
        <Pencil className="h-3.5 w-3.5" />
      </button>
      <button
        type="button"
        className="grid h-8 w-8 place-items-center rounded-md border border-subtle text-tertiary hover:bg-layer-1 hover:text-danger-primary"
        aria-label="Delete test case"
        title="Delete"
        onClick={() => props.onDelete(testCase)}
      >
        <Trash2 className="h-3.5 w-3.5" />
      </button>
    </div>
  );

  // recording the result: the result buttons, remark, and for a failed case its category, evidence and bug
  const recorder = !run ? (
    <p className="rounded-md bg-layer-1 p-3 text-12 text-secondary">
      Start a test run to record results for this case.
    </p>
  ) : !row ? (
    <p className="rounded-md bg-layer-1 p-3 text-12 text-secondary">This case is not part of {run.name}.</p>
  ) : (
    <>
      <fieldset disabled={!canRecord} className="flex flex-col gap-2">
        <legend className={cn(labelClass, isPage && "flex w-full items-center justify-between gap-2")}>
          <span>
            {isPage ? "Record the result" : `Result in ${run.name}`}
            {run.status === "closed" && " (closed, read-only)"}
          </span>
        </legend>
        {isPage ? (
          <div className="flex flex-col gap-1.5">
            <QaSelect
              ariaLabel="Result"
              value={result}
              disabled={!canRecord}
              onChange={(value) => void onRecord(caseId, { result: value as TQaResult })}
              options={resultValues.map((option) => ({
                value: option.key,
                label: option.label,
                hint: [
                  RESULT_GROUPS.find((g) => g.kinds.includes(option.counts_as))?.label,
                  option.shortcut && `key ${option.shortcut.toUpperCase()}`,
                ]
                  .filter(Boolean)
                  .join(" · "),
              }))}
            />
          </div>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {resultValues.map((option) => (
              <button
                key={option.key}
                type="button"
                title={option.shortcut ? `${option.description} (${option.shortcut})` : option.description}
                aria-pressed={result === option.key}
                onClick={() => void onRecord(caseId, { result: option.key })}
                className={cn(
                  "rounded font-semibold transition-shadow disabled:cursor-not-allowed",
                  isPage ? "px-3 py-1.5 text-13" : "px-2 py-1 text-12",
                  resultClass(option),
                  result === option.key ? "ring-2 ring-accent-strong" : "opacity-80 hover:opacity-100"
                )}
              >
                {option.label}
              </button>
            ))}
          </div>
        )}
      </fieldset>

      <div>
        <label className={labelClass} htmlFor="qa-remark">
          Remark
        </label>
        <textarea
          id="qa-remark"
          className={inputClass}
          rows={2}
          value={remark}
          disabled={!canRecord}
          onChange={(e) => setRemark(e.target.value)}
          onBlur={() => {
            if (remark !== (row.remark ?? "")) void onRecord(caseId, { remark });
          }}
          placeholder="A note, or what exactly blocks the case"
        />
      </div>

      {blockedReason && (
        <div className="rounded-md border border-warning-subtle bg-warning-subtle p-3 text-12 text-warning-primary">
          Say what is blocking it in Remark. It counts in Blocked by {blockedReason.label.toLowerCase()}.
        </div>
      )}

      {isFailed(result) && (
        <div className="flex flex-col gap-3 rounded-md border border-danger-subtle p-3">
          <div>
            <span className={labelClass}>Category (becomes the bug&apos;s severity)</span>
            <QaSelect
              ariaLabel="Category"
              value={testCase.category}
              disabled={!canRecord}
              placeholder="Choose a category…"
              onChange={(value) => void setCategory(value as TQaCategory)}
              options={severities.map((c) => ({ value: c.key, label: c.name }))}
            />
          </div>
          <div className="flex flex-col gap-2">
            <span className={labelClass}>Evidence</span>
            {evidence?.length ? (
              <QaEvidenceList evidence={evidence} onRemove={canRecord ? (id) => void removeEvidence(id) : undefined} />
            ) : (
              <p className="text-12 text-tertiary">No evidence yet.</p>
            )}
            {canRecord && (qaSettings?.evidence_images_enabled ?? true) && (
              <QaImagePaste
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                maxMb={qaSettings?.evidence_image_max_mb}
                onUploaded={async (image) => {
                  if (!run) return;
                  try {
                    await qaService.addImageEvidence(workspaceSlug, projectId, run.id, caseId, image.id);
                    await mutateEvidence();
                    onCaseChanged();
                  } catch (error) {
                    qaToastError(error, "Image not added");
                  }
                }}
              />
            )}
            {canRecord && jamEnabled && (
              <div className="flex gap-2">
                <input
                  className={inputClass}
                  value={jamUrl}
                  onChange={(e) => setJamUrl(e.target.value)}
                  placeholder="https://jam.dev/c/…"
                  aria-label="Jam recording link"
                />
                <Button variant="secondary" size="sm" loading={addingJam} onClick={() => void addJam()}>
                  Add
                </Button>
              </div>
            )}
          </div>
          {row.bug ? (
            <Link
              className="text-13 font-medium text-accent-primary hover:underline"
              href={qaPath(workspaceSlug, projectId, `defects/${run.id}/${caseId}`)}
            >
              Bug raised: open the defect →
            </Link>
          ) : (
            canEdit &&
            run.status !== "closed" && (
              <Link href={qaPath(workspaceSlug, projectId, `defects/new?run=${run.id}&case=${caseId}`)}>
                <Button variant="primary" size="sm" className="w-full">
                  Create bug from this case
                </Button>
              </Link>
            )
          )}
        </div>
      )}
    </>
  );

  if (isPage)
    return (
      <div className="flex flex-col gap-5 px-4 pb-8">
        <div className="flex items-start gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5 text-12 text-tertiary">
              <span className="font-mono font-semibold text-secondary">{testCase.key}</span>
            </div>
            <h1 className="mt-1 text-24 leading-snug font-semibold text-primary">{testCase.title}</h1>
            <div className="mt-2">{chips}</div>
            {testCase.description && (
              <p className="mt-3 max-w-3xl text-14 leading-relaxed whitespace-pre-wrap text-secondary">
                {testCase.description}
              </p>
            )}
          </div>
          {actions}
        </div>

        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)_320px]">
          {/* what must be true before, and what should happen */}
          <div className="flex min-w-0 flex-col gap-4">
            <PageSection label="Precondition" icon={<ListChecks className="h-3.5 w-3.5" />}>
              <p className="text-14 leading-relaxed whitespace-pre-wrap text-primary">
                {testCase.precondition || <span className="text-tertiary">None</span>}
              </p>
            </PageSection>
            <PageSection
              label="Expected result"
              icon={<CircleCheck className="h-3.5 w-3.5 text-success-primary" />}
              className="border-success-subtle bg-success-subtle/40"
            >
              <p className="text-14 leading-relaxed whitespace-pre-wrap text-primary">
                {testCase.expected_result || <span className="text-tertiary">Not written yet</span>}
              </p>
            </PageSection>
          </div>
          {/* how to do it */}
          <PageSection label="Steps" icon={<Footprints className="h-3.5 w-3.5" />}>
            {testCase.steps ? <Steps text={testCase.steps} /> : <p className="text-14 text-tertiary">No steps yet.</p>}
          </PageSection>
          {/* where it stands, and recording it */}
          <aside className="flex flex-col gap-3 lg:col-span-2 xl:sticky xl:top-4 xl:col-span-1">
            {run && row ? (
              <ResultCard
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                caseId={caseId}
                run={run}
                row={row}
                label={resultValue?.label ?? "Not run"}
                tone={resultValue ? resultClass(resultValue) : ""}
                evidence={!canRecord && isFailed(result) ? evidence : undefined}
              />
            ) : (
              <p className="rounded-lg border border-subtle p-4 text-13 text-secondary">
                {run ? `This case is not part of ${run.name}.` : "Start a test run to record results for this case."}
              </p>
            )}
            {canRecord && (
              <section className="flex flex-col gap-4 rounded-lg border border-subtle p-4">{recorder}</section>
            )}
          </aside>
        </div>
      </div>
    );

  return (
    <div className="flex h-full flex-col">
      {isPage ? (
        <div className="flex items-start gap-4 px-4 pt-4 pb-5">
          <div className="min-w-0 flex-1">
            <span className="font-mono rounded-md bg-layer-2 px-2 py-0.5 text-12 font-semibold text-secondary">
              {testCase.key}
            </span>
            <h1 className="mt-2 text-24 leading-tight font-semibold text-primary">{testCase.title}</h1>
            <div className="mt-2.5">{chips}</div>
          </div>
          {actions}
        </div>
      ) : (
        <div className="flex items-start gap-2 border-b border-subtle px-4 py-3">
          <div className="min-w-0 flex-1">
            <div className="text-12 font-medium text-tertiary">{testCase.key}</div>
            <h2 className={isPage ? "text-24 font-semibold text-primary" : "text-14 font-semibold text-primary"}>
              {testCase.title}
            </h2>
            <div className="mt-1 flex flex-wrap gap-2 text-11 text-secondary">
              {testCase.category && (
                <span className="flex items-center gap-1">
                  Category: <QaOptionBadge kind="severity" value={testCase.category} />
                </span>
              )}
              <span>Automation: {testCase.automation ? "Yes" : "No"}</span>
              {testCase.is_smoke && <span>Smoke set</span>}
            </div>
          </div>
          {canEdit && (
            <div className="flex gap-1">
              <button
                type="button"
                className="rounded p-1.5 text-tertiary hover:bg-layer-transparent-hover hover:text-primary"
                aria-label="Edit test case"
                onClick={() => props.onEdit(testCase)}
              >
                <Pencil className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                className="rounded p-1.5 text-tertiary hover:bg-layer-transparent-hover hover:text-danger-primary"
                aria-label="Delete test case"
                onClick={() => props.onDelete(testCase)}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </div>
      )}

      <div
        className={isPage ? "flex flex-col gap-4 px-4 pb-6" : "flex flex-1 flex-col gap-4 overflow-y-auto px-4 py-4"}
      >
        {isPage ? (
          <>
            {testCase.description && (
              <p className="text-15 leading-relaxed whitespace-pre-wrap text-secondary">{testCase.description}</p>
            )}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
              {/* what must be true before, and what should happen */}
              <div className="flex min-w-0 flex-col gap-4">
                <PageSection label="Precondition" icon={<ListChecks className="h-3.5 w-3.5" />}>
                  <p className="text-14 leading-relaxed whitespace-pre-wrap text-primary">
                    {testCase.precondition || <span className="text-tertiary">None</span>}
                  </p>
                </PageSection>
                <PageSection
                  label="Expected result"
                  icon={<CircleCheck className="h-3.5 w-3.5 text-success-primary" />}
                  className="border-success-subtle bg-success-subtle/40"
                >
                  <p className="text-14 leading-relaxed whitespace-pre-wrap text-primary">
                    {testCase.expected_result || <span className="text-tertiary">Not written yet</span>}
                  </p>
                </PageSection>
              </div>
              {/* how to do it */}
              <PageSection label="Steps" icon={<Footprints className="h-3.5 w-3.5" />} className="self-start">
                {testCase.steps ? (
                  <Steps text={testCase.steps} />
                ) : (
                  <p className="text-14 text-tertiary">No steps written yet.</p>
                )}
              </PageSection>
            </div>
          </>
        ) : (
          <div className="contents">
            <Block label="Description" text={testCase.description} />
            <Block label="Precondition" text={testCase.precondition} />
            <Block label="Steps to reproduce" text={testCase.steps} />
            <Block label="Expected result" text={testCase.expected_result} />
          </div>
        )}
        <div
          className={
            isPage
              ? cn(
                  "flex flex-col gap-4 rounded-lg border border-subtle bg-layer-1/40 p-4",
                  run && row && !canRecord && "hidden"
                )
              : "contents"
          }
        >
          {recorder}
        </div>
      </div>

      {!isPage && (
        <div className="flex justify-between gap-2 border-t border-subtle px-4 py-2.5">
          <Button variant="secondary" size="sm" disabled={!props.onPrev} onClick={props.onPrev}>
            ← Previous
          </Button>
          <span className="hidden self-center text-11 text-tertiary sm:block">
            j / k to move, letter keys set a result
          </span>
          <Button variant="secondary" size="sm" disabled={!props.onNext} onClick={props.onNext}>
            Next →
          </Button>
        </div>
      )}
    </div>
  );
}
