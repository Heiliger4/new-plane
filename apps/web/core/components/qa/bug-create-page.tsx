import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR, { useSWRConfig } from "swr";
import { ArrowLeft, Crown, Plus, Trash2, Video } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaBug, TQaBugFormData, TQaCategory } from "@plane/types";
import { Avatar, Loader } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// components
import { useGlobalTeams } from "@/components/project-teamspaces/global/use-global-teams";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";
import { qaService } from "@/services/qa.service";
// local imports
import { QaEmpty } from "./common";
import { QaEvidenceList } from "./evidence-list";
import { qaPriorityIcon, qaStatusIcon } from "./icons";
import { CALLER_CHANNELS, JAM_LINK, qaPath } from "./constants";
import { useQaDefectStatuses, useQaOptions } from "./result-values";
import { useQaTrackerOptional } from "./tracker-context";
import { inputClass, qaErrorMessage, qaToastSuccess } from "./helpers";
import { useQaModule } from "./module-context";
import { QaImagePaste } from "./image-paste";
import { QaImageViewer } from "./image-viewer";
import type { TQaUploadedImage } from "./image-paste";
import { QaMultiSelect, QaSelect } from "./select";
import { QaStepsInput } from "./steps-input";
import { WorkItemCasePicker } from "./work-item-case-picker";
import { QaWorkItemSelect } from "./work-item-select";
import type { TQaWorkItemRef } from "./work-item-select";
import { qaKeys, useQaPermissions, useQaRuns, useQaServices, useQaSettings } from "./use-qa";

type Props = { workspaceSlug: string; projectId: string };

const emptyForm = (): TQaBugFormData => ({
  name: "",
  description: "",
  steps: "",
  expected_result: "",
  actual_result: "",
  severity: "",
  priority: "",
  assignee_ids: [],
  labels: [],
  found_in_build: "",
  environment: "",
  evidence_urls: [],
});

function FieldLabel(props: { children: React.ReactNode; required?: boolean; htmlFor?: string }) {
  const content = (
    <>
      {props.children}
      {props.required && <span className="ml-0.5 text-danger-primary">*</span>}
    </>
  );
  return props.htmlFor ? (
    <label htmlFor={props.htmlFor} className="mb-1 block text-12 font-medium text-secondary">
      {content}
    </label>
  ) : (
    <span className="mb-1 block text-12 font-medium text-secondary">{content}</span>
  );
}

/**
 * Project → QA → Defects → New bug, as a page. From a failed case (?run=&case=) it starts filled in from the case;
 * without one it reports a defect found outside the test cases. QA keeps the bug (it is not a work item).
 */
type FormProps = Props & {
  runId?: string;
  caseId?: string;
  /** "page": the full-page form; "modal": the same form inside a dialog */
  variant: "page" | "modal";
  onCreated?: (bug: TQaBug) => void;
  onCancel?: () => void;
  /** edit this bug instead of creating one */
  bug?: TQaBug;
  onSaved?: (bug: TQaBug) => void;
  /** Add to defect: the work item it is raised from (the form starts from it, and picks the service's cases) */
  workItem?: { id: string; name: string; description: string };
  /** shown under the title in the dialog (Add to defect: the tracker and module pickers) */
  header?: React.ReactNode;
};

/** The bug form, shared by the full page (from a failed case) and the Report a defect dialog. */
const teamspaceService = new ProjectTeamspaceService();

export const QaBugForm = observer(function QaBugForm(props: FormProps) {
  const { workspaceSlug, projectId, runId, caseId, variant, workItem } = props;
  const isPage = variant === "page";
  const router = useAppRouter();
  const fromCase = !!(runId && caseId);
  const { mutate: globalMutate } = useSWRConfig();
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "issues");
  const { module } = useQaModule();
  const { data: settings } = useQaSettings(workspaceSlug, projectId);
  const { options: severities } = useQaOptions("severity", workspaceSlug);
  const { options: priorities } = useQaOptions("priority", workspaceSlug);
  const { options: qaLabels } = useQaOptions("label", workspaceSlug);
  // a tracker without test cases has no runs or services
  const withCases = !!useQaTrackerOptional()?.tracker?.has_test_cases;
  const { data: runs } = useQaRuns(workspaceSlug, projectId, withCases ? module?.id : undefined);
  const { data: services } = useQaServices(workspaceSlug, projectId, withCases ? module?.id : undefined);
  const { data: result } = useSWR(fromCase ? `QA_RESULT_${runId}_${caseId}` : null, () =>
    qaService.getResult(workspaceSlug, projectId, runId!, caseId!)
  );
  const { data: testCase } = useSWR(fromCase ? qaKeys.case(caseId!) : null, () =>
    qaService.getCase(workspaceSlug, projectId, caseId!)
  );
  const { data: carried } = useSWR(fromCase ? qaKeys.evidence(runId!, caseId!) : null, () =>
    qaService.listEvidence(workspaceSlug, projectId, runId!, caseId!)
  );

  const editing = props.bug;
  const [form, setForm] = useState<TQaBugFormData>(() =>
    editing
      ? {
          ...emptyForm(),
          name: editing.title,
          description: editing.description,
          steps: editing.steps,
          expected_result: editing.expected_result,
          actual_result: editing.actual_result,
          severity: editing.severity,
          priority: editing.priority,
          assignee_ids: editing.assignee_ids,
          team_ids: editing.team_ids ?? (editing.team_id ? [editing.team_id] : []),
          labels: editing.labels,
          found_in_build: editing.found_in_build,
          environment: editing.environment,
          caller_name: editing.caller_name ?? "",
          caller_phone: editing.caller_phone ?? "",
          caller_channel: editing.caller_channel ?? "",
          caller_account: editing.caller_account ?? "",
        }
      : workItem
        ? { ...emptyForm(), name: workItem.name, description: workItem.description }
        : emptyForm()
  );
  const [serviceId, setServiceIdState] = useState("");
  // a defect found outside the test cases: the work item it belongs to, when there is one
  const [linked, setLinked] = useState<TQaWorkItemRef | null>(null);
  // Add to defect: the service's test cases it covers
  const [caseIds, setCaseIds] = useState<string[]>([]);
  const setServiceId = (id: string) => {
    setServiceIdState(id);
    setCaseIds([]);
  };
  const [jam, setJam] = useState("");
  // images pasted, dropped or chosen as evidence (already uploaded)
  const [images, setImages] = useState<TQaUploadedImage[]>([]);
  const [viewing, setViewing] = useState<number | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [filled, setFilled] = useState(false);
  const set = <K extends keyof TQaBugFormData>(key: K, value: TQaBugFormData[K]) =>
    setForm((f) => ({ ...f, [key]: value }));
  // the team that has it: its people are the ones to assign
  const { teams } = useGlobalTeams(workspaceSlug);
  const {
    project: { getProjectMemberIds },
  } = useMember();
  const { getUserDetails } = useMember();
  const { data: currentUser } = useUser();
  const tracker = useQaTrackerOptional()?.tracker;
  // a new issue starts with the reporter's teamspace (the one tied to the tracker, else their own)
  const myTeam =
    teams.find((t) => tracker?.team_ids.includes(t.id) && currentUser && t.member_ids.includes(currentUser.id)) ??
    teams.find((t) => currentUser && t.member_ids.includes(currentUser.id));
  useEffect(() => {
    if (!editing && form.team_ids === undefined && myTeam) setForm((f) => ({ ...f, team_ids: [myTeam.id] }));
  }, [editing, form.team_ids, myTeam]);
  // the statuses the reporter's teamspaces may set (the server checks the same); admins may set any
  const { data: statuses = [] } = useQaDefectStatuses(workspaceSlug);
  const { isAdmin } = useQaPermissions(workspaceSlug, projectId, "issues");
  const myTeamIds = new Set(teams.filter((t) => currentUser && t.member_ids.includes(currentUser.id)).map((t) => t.id));
  const defaultStatus = statuses.find((st) => st.is_default) ?? statuses[0];
  const settableStatuses = statuses.filter(
    (st) =>
      st.id === defaultStatus?.id ||
      isAdmin ||
      !st.set_team_ids.length ||
      st.set_team_ids.some((id) => myTeamIds.has(id))
  );
  const chosenTeams = teams.filter((t) => form.team_ids?.includes(t.id));
  // the leads of the chosen teamspaces in this project
  const { data: projectTeams } = useSWR(`QA_PROJECT_TEAMS_${projectId}`, () =>
    teamspaceService.list(workspaceSlug, projectId)
  );
  const leadIds = new Set(
    (projectTeams ?? []).filter((pt) => form.team_ids?.includes(pt.global_team_id ?? "")).flatMap((pt) => pt.lead_ids)
  );
  const projectMemberIds = getProjectMemberIds(projectId, false);
  // the people of any chosen teamspace
  const assignable = chosenTeams.length
    ? (projectMemberIds ?? []).filter((id) => chosenTeams.some((t) => t.member_ids.includes(id)))
    : undefined;

  // from a failed case: fill the form in once, from the case, its remark and its run
  useEffect(() => {
    if (!fromCase || filled || !result || !testCase) return;
    const run = runs?.find((r) => r.id === result.run.id);
    setForm((f) => ({
      ...f,
      name: testCase.title,
      description: testCase.description ?? "",
      steps: testCase.steps ?? "",
      expected_result: testCase.expected_result ?? "",
      actual_result: result.remark,
      severity: testCase.category,
      found_in_build: run?.build ?? "",
      environment: run?.environment ?? "",
      assignee_ids: [],
    }));
    setFilled(true);
  }, [fromCase, filled, result, testCase, runs]);

  // the workspace's list, plus the value already chosen (a run's environment that is no longer listed)
  const environments = useMemo(() => {
    const list = settings?.environments ?? [];
    return form.environment && !list.includes(form.environment) ? [form.environment, ...list] : list;
  }, [settings?.environments, form.environment]);

  const required = useMemo(() => {
    const fields = new Set([...(settings?.required_bug_fields ?? []), "priority"]);
    const rule = settings?.evidence_required;
    const severityNeedsEvidence = severities.some((s) => s.key === form.severity && s.needs_evidence);
    if (rule === "every" || (rule === "critical_major" && severityNeedsEvidence)) fields.add("evidence");
    return fields;
  }, [settings, form.severity, severities]);
  // a help desk ticket: the caller first, and only the QA fields its rules require
  const helpdesk = !!tracker?.is_helpdesk;
  const shows = (field: string) => !helpdesk || required.has(field);

  const carryCount = settings?.evidence_carry_to_bug ? (carried?.length ?? 0) : 0;

  const addJam = () => {
    const url = jam.trim();
    if (!url) return;
    if (!JAM_LINK.test(url)) {
      setErrors((e) => ({ ...e, evidence_urls: "Paste a Jam recording link, like https://jam.dev/c/…" }));
      return;
    }
    set("evidence_urls", [...form.evidence_urls, url]);
    setJam("");
    setErrors(({ evidence_urls: _, ...rest }) => rest);
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setErrors({});
    try {
      if (editing) {
        const { run_id: _r, case_id: _c, module_id: _m, service_id: _s, evidence_urls: _e, ...changes } = form;
        const saved = await qaService.updateBug(workspaceSlug, projectId, editing.id, changes);
        qaToastSuccess(`${saved.key} saved`);
        void globalMutate((key) => typeof key === "string" && key.startsWith("QA_"));
        props.onSaved?.(saved);
        return;
      }
      const bug = await qaService.createBug(workspaceSlug, projectId, {
        ...form,
        evidence_asset_ids: images.map((image) => image.id),
        ...(fromCase
          ? { run_id: runId, case_id: caseId }
          : { module_id: module?.id ?? null, service_id: serviceId || null }),
        ...(workItem ? { source_issue_id: workItem.id, case_ids: caseIds } : {}),
        ...(!workItem && !fromCase && linked ? { source_issue_id: linked.id, link_only: true } : {}),
      });
      qaToastSuccess(`${bug.key} created`, bug.title);
      void globalMutate((key) => typeof key === "string" && key.startsWith("QA_"));
      if (isPage) router.push(qaPath(workspaceSlug, projectId, `defects/bugs/${bug.id}`));
      else props.onCreated?.(bug);
    } catch (error) {
      if (error && typeof error === "object" && !("error" in error)) {
        setErrors(
          Object.fromEntries(
            Object.entries(error as Record<string, unknown>).map(([k, v]) => [
              k,
              Array.isArray(v) ? String(v[0]) : String(v),
            ])
          )
        );
      } else {
        setErrors({ form: qaErrorMessage(error, "The bug was not created.") });
      }
    } finally {
      setSaving(false);
    }
  };

  if (!canEdit)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="Only project members can raise bugs" />
      </div>
    );
  if (fromCase && (!result || !testCase))
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="60px" />
        <Loader.Item height="400px" />
      </Loader>
    );
  if (fromCase && result?.bug_id)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="This failed case already has a bug">
          <Link
            className="text-accent-primary"
            href={qaPath(workspaceSlug, projectId, `defects/bugs/${result.bug_id}`)}
          >
            Open the bug
          </Link>
        </QaEmpty>
      </div>
    );

  const error = (key: string) =>
    errors[key] ? <p className="mt-1 text-12 text-danger-primary">{errors[key]}</p> : null;

  return (
    <form
      onSubmit={(e) => void submit(e)}
      className={
        isPage
          ? "mx-auto flex w-full max-w-[1100px] flex-col gap-5 px-page-x py-5"
          : "flex flex-col gap-4 p-5 text-left"
      }
    >
      {isPage ? (
        <>
          <Link
            href={
              fromCase
                ? qaPath(workspaceSlug, projectId, `defects/${runId}/${caseId}`)
                : qaPath(workspaceSlug, projectId, "defects")
            }
            className="flex w-fit items-center gap-1.5 text-13 text-secondary hover:text-primary"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {fromCase ? "Back to the failed case" : helpdesk ? "Tickets" : "Defects"}
          </Link>

          <div className="border-b border-subtle pb-4">
            <h1 className="text-20 font-semibold text-primary">
              {fromCase
                ? "Create a bug from a failed case"
                : helpdesk
                  ? "New ticket"
                  : withCases
                    ? "Report a defect"
                    : "Report an issue"}
            </h1>
            <p className={cn("mt-1 text-13 text-secondary", helpdesk && "hidden")}>
              {fromCase && result
                ? `${result.service_name} / ${result.case.key} · ${result.run.name}. The form starts from the case; change what you need.`
                : `A defect found outside the test cases, in ${module?.name ?? "this project"}.`}
            </p>
          </div>
        </>
      ) : (
        <div>
          <h3 className="text-18 font-medium text-primary">{workItem ? "Add to defect" : "Report a defect"}</h3>
          <p className="mt-0.5 text-12 text-secondary">
            {workItem ? workItem.name : `Found outside the test cases, in ${module?.name ?? "this project"}.`}
          </p>
          {workItem && props.header}
        </div>
      )}

      {errors.form && (
        <div className="rounded-md border border-danger-subtle bg-danger-subtle px-3 py-2 text-13 text-danger-primary">
          {errors.form}
        </div>
      )}

      <div className={isPage ? "grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_320px]" : "flex flex-col gap-4"}>
        <div className="flex min-w-0 flex-col gap-4">
          {workItem && withCases && (
            <WorkItemCasePicker
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              services={services ?? []}
              serviceId={serviceId}
              onServiceChange={setServiceId}
              caseIds={caseIds}
              onCasesChange={setCaseIds}
              error={error("service_id") ?? error("case_ids")}
            />
          )}
          {helpdesk && (
            <div className="grid grid-cols-2 gap-3 rounded-lg border border-subtle p-3 md:grid-cols-4">
              <div>
                <FieldLabel htmlFor="qa-caller-name">Caller</FieldLabel>
                <input
                  id="qa-caller-name"
                  className={inputClass}
                  value={form.caller_name ?? ""}
                  maxLength={255}
                  onChange={(e) => set("caller_name", e.target.value)}
                />
              </div>
              <div>
                <FieldLabel htmlFor="qa-caller-phone">Phone</FieldLabel>
                <input
                  id="qa-caller-phone"
                  className={inputClass}
                  value={form.caller_phone ?? ""}
                  maxLength={64}
                  onChange={(e) => set("caller_phone", e.target.value)}
                />
              </div>
              <div>
                <FieldLabel htmlFor="qa-caller-account">Account</FieldLabel>
                <input
                  id="qa-caller-account"
                  className={inputClass}
                  value={form.caller_account ?? ""}
                  maxLength={64}
                  onChange={(e) => set("caller_account", e.target.value)}
                />
              </div>
              <div>
                <FieldLabel>Channel</FieldLabel>
                <QaSelect
                  ariaLabel="Channel"
                  value={form.caller_channel ?? ""}
                  placeholder="Channel"
                  onChange={(value) => set("caller_channel", value)}
                  options={CALLER_CHANNELS}
                />
              </div>
            </div>
          )}
          <div>
            <FieldLabel htmlFor="qa-bug-title" required>
              {helpdesk ? "Subject" : "Title"}
            </FieldLabel>
            <input
              id="qa-bug-title"
              className={cn(inputClass, "text-14")}
              value={form.name}
              maxLength={255}
              required
              placeholder="What is wrong, in a few words"
              onChange={(e) => set("name", e.target.value)}
            />
            {error("name")}
          </div>
          <div>
            <FieldLabel htmlFor="qa-bug-description">{helpdesk ? "What the caller said" : "Description"}</FieldLabel>
            <textarea
              id="qa-bug-description"
              className={inputClass}
              rows={3}
              value={form.description}
              onChange={(e) => set("description", e.target.value)}
            />
          </div>
          {shows("steps") && (
            <div>
              <FieldLabel htmlFor="qa-bug-steps" required={required.has("steps")}>
                Steps to reproduce
              </FieldLabel>
              <QaStepsInput
                id="qa-bug-steps"
                className={inputClass}
                rows={5}
                value={form.steps}
                onChange={(value) => set("steps", value)}
                placeholder={"1. Log in\n2. Open Unlink Device"}
              />
              {error("steps")}
            </div>
          )}
          {(shows("expected") || shows("actual")) && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <FieldLabel htmlFor="qa-bug-expected" required={required.has("expected")}>
                  Expected result
                </FieldLabel>
                <textarea
                  id="qa-bug-expected"
                  className={inputClass}
                  rows={3}
                  value={form.expected_result}
                  onChange={(e) => set("expected_result", e.target.value)}
                />
                {error("expected")}
              </div>
              <div>
                <FieldLabel htmlFor="qa-bug-actual" required={required.has("actual")}>
                  Actual result
                </FieldLabel>
                <textarea
                  id="qa-bug-actual"
                  className={inputClass}
                  rows={3}
                  value={form.actual_result}
                  onChange={(e) => set("actual_result", e.target.value)}
                />
                {error("actual")}
              </div>
            </div>
          )}

          {!editing && (
            <div className="flex flex-col gap-2">
              <FieldLabel required={required.has("evidence")}>{helpdesk ? "Attachments" : "Evidence"}</FieldLabel>
              {carryCount > 0 && carried && (
                <div className="flex flex-col gap-1.5">
                  <span className="text-12 text-tertiary">From the failed case</span>
                  <QaEvidenceList evidence={carried} />
                </div>
              )}
              {form.evidence_urls.map((url) => (
                <div key={url} className="flex items-center gap-2 rounded-md bg-layer-1 px-3 py-2 text-12">
                  <Video className="h-3.5 w-3.5 text-secondary" />
                  <span className="min-w-0 flex-1 truncate text-primary">{url}</span>
                  <button
                    type="button"
                    aria-label="Remove link"
                    className="text-tertiary hover:text-danger-primary"
                    onClick={() =>
                      set(
                        "evidence_urls",
                        form.evidence_urls.filter((u) => u !== url)
                      )
                    }
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
              {(settings?.evidence_jam_enabled ?? true) && (
                <div className="flex gap-2">
                  <input
                    className={inputClass}
                    value={jam}
                    placeholder="https://jam.dev/c/…"
                    aria-label="Jam recording link"
                    onChange={(e) => setJam(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        addJam();
                      }
                    }}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    prependIcon={<Plus className="h-3.5 w-3.5" />}
                    onClick={addJam}
                  >
                    Add
                  </Button>
                </div>
              )}
              {(settings?.evidence_images_enabled ?? true) && (
                <>
                  {images.length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {images.map((image) => (
                        <div
                          key={image.id}
                          className="group relative h-20 w-28 overflow-hidden rounded-md border border-subtle"
                        >
                          <button
                            type="button"
                            className="h-full w-full cursor-zoom-in"
                            aria-label={`Open ${image.name}`}
                            onClick={() => setViewing(images.findIndex((i) => i.id === image.id))}
                          >
                            <img src={image.preview} alt={image.name} className="h-full w-full object-cover" />
                          </button>
                          <button
                            type="button"
                            aria-label={`Remove ${image.name}`}
                            onClick={() => setImages((list) => list.filter((i) => i.id !== image.id))}
                            className="absolute top-1 right-1 grid h-6 w-6 place-items-center rounded-full bg-black/60 text-white opacity-0 group-hover:opacity-100"
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                  <QaImageViewer
                    images={images.map((i) => ({ src: i.preview, name: i.name }))}
                    index={viewing}
                    onChange={setViewing}
                  />
                  <QaImagePaste
                    workspaceSlug={workspaceSlug}
                    projectId={projectId}
                    maxMb={settings?.evidence_image_max_mb}
                    onUploaded={(image) => setImages((list) => [...list, image])}
                  />
                </>
              )}
              {error("evidence_urls")}
              {error("evidence")}
            </div>
          )}
        </div>

        <aside
          className={
            isPage ? "flex flex-col gap-4 rounded-lg border border-subtle p-4" : "grid grid-cols-1 gap-4 sm:grid-cols-2"
          }
        >
          {!fromCase && !editing && withCases && !workItem && (
            <div>
              <FieldLabel>Service</FieldLabel>
              <QaSelect
                ariaLabel="Service"
                value={serviceId}
                onChange={setServiceId}
                options={[
                  { value: "", label: "Not one service" },
                  ...(services ?? []).map((s) => ({ value: s.id, label: s.name })),
                ]}
              />
              {error("service_id")}
            </div>
          )}
          {!fromCase && !editing && !workItem && (
            <div>
              <FieldLabel>Work item</FieldLabel>
              <QaWorkItemSelect
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                value={linked}
                onChange={setLinked}
                placeholder="None"
                optional
              />
              {error("source_issue_id")}
            </div>
          )}
          {!helpdesk && (
            <div>
              <FieldLabel>Severity</FieldLabel>
              <QaSelect
                ariaLabel="Severity"
                value={form.severity}
                onChange={(value) => set("severity", value as TQaCategory)}
                options={[
                  { value: "", label: "Not set" },
                  ...severities.map((c) => ({ value: c.key, label: c.name, color: c.color })),
                ]}
              />
              {error("severity")}
            </div>
          )}
          <div>
            <FieldLabel required>Priority</FieldLabel>
            <QaSelect
              ariaLabel="Priority"
              value={form.priority}
              placeholder="Choose a priority"
              onChange={(value) => set("priority", value)}
              options={priorities.map((p) => ({ value: p.key, label: p.name, icon: qaPriorityIcon(p.issue_priority) }))}
            />
            {error("priority")}
          </div>
          {!editing && (
            <div>
              <FieldLabel>Status</FieldLabel>
              <QaSelect
                ariaLabel="Status"
                value={form.status_id ?? defaultStatus?.id ?? ""}
                onChange={(value) => set("status_id", value)}
                options={settableStatuses.map((st) => ({
                  value: st.id,
                  label: st.name,
                  icon: qaStatusIcon(st.kind, st.color),
                }))}
              />
            </div>
          )}
          <div>
            <FieldLabel required={required.has("assignee")}>Assign to</FieldLabel>
            <QaMultiSelect
              ariaLabel="Teamspaces"
              value={form.team_ids ?? []}
              placeholder="Choose teamspaces"
              onChange={(ids) => {
                const next = teams.filter((t) => ids.includes(t.id));
                // assignees outside every chosen teamspace leave it
                setForm((f) => ({
                  ...f,
                  team_ids: ids,
                  assignee_ids: f.assignee_ids.filter((id) => next.some((t) => t.member_ids.includes(id))),
                }));
              }}
              options={teams.map((t) => ({ value: t.id, label: t.name }))}
            />
            {chosenTeams.length > 0 && (
              <div className="mt-2">
                {(assignable ?? []).length ? (
                  <QaMultiSelect
                    ariaLabel="Assignees"
                    value={form.assignee_ids}
                    onChange={(ids) => set("assignee_ids", ids)}
                    placeholder="Choose people"
                    options={[...(assignable ?? [])]
                      // the team's leads first (on a copy; toSorted is newer than the build target)
                      // oxlint-disable-next-line unicorn/no-array-sort
                      .sort((x, y) => Number(leadIds.has(y)) - Number(leadIds.has(x)))
                      .map((id) => {
                        const person = getUserDetails(id);
                        return {
                          value: id,
                          label: person?.display_name ?? "Member",
                          icon: (
                            <Avatar
                              name={person?.display_name}
                              src={person?.avatar_url ? getFileURL(person.avatar_url) : undefined}
                              size="sm"
                            />
                          ),
                          badge: leadIds.has(id) ? (
                            <span className="flex items-center gap-1 text-11 text-warning-primary" title="Team lead">
                              <Crown className="h-3 w-3" /> Lead
                            </span>
                          ) : undefined,
                        };
                      })}
                  />
                ) : (
                  <p className="text-12 text-tertiary">No one from them is in this project.</p>
                )}
              </div>
            )}
            {error("assignee")}
          </div>
          <div>
            <FieldLabel required={required.has("labels")}>Labels</FieldLabel>
            <QaMultiSelect
              ariaLabel="Labels"
              value={form.labels}
              onChange={(keys) => set("labels", keys)}
              placeholder={qaLabels.length ? "Choose labels" : "No labels"}
              disabled={!qaLabels.length}
              options={qaLabels.map((label) => ({ value: label.key, label: label.name, color: label.color }))}
            />
            {error("labels")}
          </div>
          {shows("found_in_build") && (
            <div>
              <FieldLabel htmlFor="qa-bug-build" required={required.has("found_in_build")}>
                Found in build
              </FieldLabel>
              <input
                id="qa-bug-build"
                className={inputClass}
                value={form.found_in_build}
                placeholder="2.4.0 (311)"
                onChange={(e) => set("found_in_build", e.target.value)}
              />
              {error("found_in_build")}
            </div>
          )}
          {shows("environment") && (
            <div>
              <FieldLabel required={required.has("environment")}>Environment</FieldLabel>
              {environments.length ? (
                <QaSelect
                  value={form.environment}
                  ariaLabel="Environment"
                  placeholder="Where was it found?"
                  onChange={(value) => set("environment", value)}
                  options={[
                    ...(required.has("environment") ? [] : [{ value: "", label: "Not set" }]),
                    ...environments.map((name) => ({ value: name, label: name })),
                  ]}
                />
              ) : (
                <input
                  id="qa-bug-env"
                  className={inputClass}
                  value={form.environment}
                  placeholder="UAT"
                  aria-label="Environment"
                  onChange={(e) => set("environment", e.target.value)}
                />
              )}
              {error("environment")}
            </div>
          )}
        </aside>
      </div>

      <div className={cn("flex justify-end gap-2 border-t border-subtle", isPage ? "pt-4" : "-mx-5 px-5 pt-3")}>
        {isPage ? (
          <Link
            href={
              fromCase
                ? qaPath(workspaceSlug, projectId, `defects/${runId}/${caseId}`)
                : qaPath(workspaceSlug, projectId, "defects")
            }
          >
            <Button type="button" variant="secondary">
              Cancel
            </Button>
          </Link>
        ) : (
          <Button type="button" variant="secondary" onClick={props.onCancel}>
            Cancel
          </Button>
        )}
        <Button type="submit" variant="primary" loading={saving} disabled={!form.name.trim()}>
          {editing ? "Save" : helpdesk ? "Create ticket" : "Create bug"}
        </Button>
      </div>
    </form>
  );
});

/** Project → QA → Defects → New bug, the full page: from a failed case when ?run=&case= are given. */
export const QaBugCreatePage = observer(function QaBugCreatePage(props: Props) {
  const searchParams = useSearchParams();
  return (
    <QaBugForm
      {...props}
      variant="page"
      runId={searchParams.get("run") ?? undefined}
      caseId={searchParams.get("case") ?? undefined}
    />
  );
});
