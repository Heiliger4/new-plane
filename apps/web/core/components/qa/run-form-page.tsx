import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR, { useSWRConfig } from "swr";
import { ArrowLeft, ChevronDown, ChevronRight, Search } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaRunScope, TQaTestCase, TQaTestRun } from "@plane/types";
import { Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaEmpty } from "./common";
import { qaPath } from "./constants";
import { inputClass, labelClass, qaToastError, qaToastSuccess } from "./helpers";
import { useQaModule } from "./module-context";
import { QaOptionBadge } from "./option-badge";
import { useQaResultValues } from "./result-values";
import { QaSelect } from "./select";
import { qaKeys, useQaPermissions, useQaRuns, useQaServices, useQaSettings, useQaTrackerMemberIds } from "./use-qa";

type Props = { workspaceSlug: string; projectId: string; runId?: string };

/** A checkbox that also shows "some chosen". */
function TriCheckbox(props: {
  checked: boolean;
  partial?: boolean;
  disabled?: boolean;
  label: string;
  onChange: () => void;
}) {
  return (
    <input
      type="checkbox"
      aria-label={props.label}
      checked={props.checked}
      disabled={props.disabled}
      ref={(el) => {
        if (el) el.indeterminate = !!props.partial && !props.checked;
      }}
      onChange={props.onChange}
      className="h-3.5 w-3.5 flex-shrink-0 cursor-pointer accent-[var(--color-accent-primary,#A03A43)]"
    />
  );
}

/**
 * Project → QA → Test runs → New test run (or Edit): the run's details, then every service of the module with its
 * cases to tick, and the QAs of each service (several split its cases in order).
 */
export const QaRunFormPage = observer(function QaRunFormPage(props: Props) {
  const { workspaceSlug, projectId, runId } = props;
  const router = useAppRouter();
  const { mutate: globalMutate } = useSWRConfig();
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "runs");
  const qaMemberIds = useQaTrackerMemberIds(workspaceSlug, projectId);
  const { module, refreshModules } = useQaModule();
  const { data: runs, mutate: mutateRuns } = useQaRuns(workspaceSlug, projectId, module?.id);
  const { data: services } = useQaServices(workspaceSlug, projectId, module?.id);
  const { data: settings } = useQaSettings(workspaceSlug, projectId);
  const { kindOf } = useQaResultValues(workspaceSlug);
  const { data: cases } = useSWR(module ? `QA_MODULE_CASES_${module.id}` : null, () =>
    qaService.listModuleCases(workspaceSlug, projectId, module!.id)
  );
  const editing: TQaTestRun | undefined = runId ? runs?.find((r) => r.id === runId) : undefined;
  const isEdit = !!runId;

  const [name, setName] = useState("");
  const [build, setBuild] = useState("");
  const [environment, setEnvironment] = useState("UAT");
  // a run is made for each platform chosen (none: one run)
  const [platforms, setPlatforms] = useState<string[]>([]);
  const [scope, setScope] = useState<TQaRunScope>("all");
  const [sourceRunId, setSourceRunId] = useState<string>();
  const [startNow, setStartNow] = useState(true);
  const [status, setStatus] = useState<TQaTestRun["status"]>("active");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [qa, setQa] = useState<Record<string, string[]>>({});
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [search, setSearch] = useState("");
  const [saving, setSaving] = useState(false);
  const [loaded, setLoaded] = useState(false);
  // edit: what the run held when the page opened, to send only what changed
  const [initial, setInitial] = useState<{ cases: Set<string>; qa: Record<string, string[]>; executed: Set<string> }>();

  const environments = useMemo(() => settings?.environments ?? [], [settings?.environments]);
  const pastRuns = (runs ?? []).filter((r) => r.status !== "planned" && r.id !== runId);

  const byService = useMemo(() => {
    const map: Record<string, TQaTestCase[]> = {};
    for (const c of cases ?? []) (map[c.service_id] ??= []).push(c);
    return map;
  }, [cases]);

  // create: start with every case; environment from the workspace list
  useEffect(() => {
    if (isEdit || loaded || !cases) return;
    setSelected(new Set(cases.map((c) => c.id)));
    if (environments.length && !environments.includes("UAT")) setEnvironment(environments[0]);
    if (pastRuns[0]) setSourceRunId(pastRuns[0].id);
    setLoaded(true);
  }, [isEdit, loaded, cases, environments, pastRuns]);

  // edit: fill in from the run, its cases and its QAs
  useEffect(() => {
    if (!isEdit || loaded || !editing) return;
    setName(editing.name);
    setBuild(editing.build);
    setEnvironment(editing.environment);
    setScope(editing.scope);
    setStatus(editing.status);
    Promise.all([
      qaService.listResults(workspaceSlug, projectId, editing.id),
      qaService.getRunSummary(workspaceSlug, projectId, editing.id),
    ])
      .then(([results, summary]) => {
        const inRun = new Set(results.map((r) => r.case.id));
        const qas = Object.fromEntries(summary.services.map((s) => [s.service_id, s.qa_ids]));
        setSelected(new Set(inRun));
        setQa(qas);
        setInitial({
          cases: inRun,
          qa: qas,
          executed: new Set(results.filter((r) => kindOf(r.result) !== "not_run").map((r) => r.case.id)),
        });
        setLoaded(true);
        return undefined;
      })
      .catch((error: unknown) => qaToastError(error, "The run could not be loaded"));
  }, [isEdit, loaded, editing, workspaceSlug, projectId, kindOf]);

  // create: a preset fills the selection
  const applyScope = async (next: TQaRunScope, source = sourceRunId) => {
    setScope(next);
    if (!cases) return;
    if (next === "all") setSelected(new Set(cases.map((c) => c.id)));
    else if (next === "smoke") setSelected(new Set(cases.filter((c) => c.is_smoke).map((c) => c.id)));
    else if (source) {
      try {
        const notPassed = await qaService.listResults(workspaceSlug, projectId, source, { result: "not_passed" });
        setSelected(new Set(notPassed.map((r) => r.case.id)));
      } catch (error) {
        qaToastError(error);
      }
    }
  };

  const term = search.trim().toLowerCase();
  const matches = (c: TQaTestCase) =>
    !term || c.title.toLowerCase().includes(term) || c.key.toLowerCase().includes(term);

  const toggleCase = (id: string) =>
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const setMany = (ids: string[], on: boolean) =>
    setSelected((current) => {
      const next = new Set(current);
      for (const id of ids) {
        if (on) next.add(id);
        else next.delete(id);
      }
      return next;
    });

  const chosenServices = (services ?? []).filter((s) => (byService[s.id] ?? []).some((c) => selected.has(c.id)));
  const removedWithResults = initial ? [...initial.executed].filter((id) => !selected.has(id)).length : 0;

  const submit = async () => {
    if (!module || !name.trim() || saving) return;
    setSaving(true);
    try {
      const casesOf = (serviceId: string) =>
        (byService[serviceId] ?? []).filter((c) => selected.has(c.id)).map((c) => c.id);
      if (!isEdit) {
        if (!chosenServices.length) return;
        const run = await qaService.createRun(workspaceSlug, projectId, {
          module_id: module.id,
          name: name.trim(),
          scope,
          source_run_id: scope === "not_passed" ? (sourceRunId ?? null) : null,
          build,
          environment,
          platforms,
          start: startNow,
          services: chosenServices.map((s) => ({
            service_id: s.id,
            assigned_qa_ids: qa[s.id] ?? [],
            case_ids: casesOf(s.id),
          })),
        });
        const made = run.runs ?? [run];
        qaToastSuccess(
          made.length > 1 ? `${made.length} runs created` : `${run.name} created`,
          made.length > 1 ? made.map((r) => r.name).join(", ") : `${run.counts?.total ?? 0} cases in the run.`
        );
      } else if (editing && initial) {
        const changed = (services ?? [])
          .map((s) => {
            const now = casesOf(s.id);
            const before = (byService[s.id] ?? []).filter((c) => initial.cases.has(c.id)).map((c) => c.id);
            const casesChanged = now.join(",") !== before.join(",");
            const qaChanged = (qa[s.id] ?? []).join(",") !== (initial.qa[s.id] ?? []).join(",");
            if (!casesChanged && !qaChanged) return null;
            const item: { service_id: string; case_ids?: string[]; assigned_qa_ids?: string[] } = { service_id: s.id };
            if (casesChanged) item.case_ids = now;
            // a QA change, or a service joining the run, sets who runs it
            if (qaChanged || (casesChanged && !before.length)) item.assigned_qa_ids = qa[s.id] ?? [];
            return item;
          })
          .filter((x): x is NonNullable<typeof x> => !!x);
        const run = await qaService.updateRun(workspaceSlug, projectId, editing.id, {
          name: name.trim(),
          build,
          environment,
          ...(status !== editing.status ? { status } : {}),
          ...(changed.length ? { services: changed } : {}),
        });
        qaToastSuccess(`${run.name} saved`);
        void globalMutate(qaKeys.summary(run.id));
        void globalMutate((key) => typeof key === "string" && key.startsWith("QA_RESULTS_"));
      }
      await mutateRuns();
      void refreshModules();
      void globalMutate((key) => typeof key === "string" && key.startsWith(`QA_SERVICES_${projectId}`));
      router.push(qaPath(workspaceSlug, projectId, "runs"));
    } catch (error) {
      qaToastError(error, isEdit ? "Not saved" : "Run not created");
    } finally {
      setSaving(false);
    }
  };

  const backHref = qaPath(workspaceSlug, projectId, "runs");

  if (!canEdit)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="Only members can plan test runs" />
      </div>
    );
  if (isEdit && runs && !editing)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="Test run not found">
          <Link className="text-accent-primary" href={backHref}>
            Back to Test runs
          </Link>
        </QaEmpty>
      </div>
    );
  if (!cases || !services || (isEdit && !loaded))
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="60px" />
        <Loader.Item height="420px" />
      </Loader>
    );
  if (editing?.status === "closed")
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="This run is closed">A closed run is read-only. Reopen it from Test runs to change it.</QaEmpty>
      </div>
    );

  const envOptions = [
    { value: "", label: "Not set" },
    ...(environment && !environments.includes(environment) ? [{ value: environment, label: environment }] : []),
    ...environments.map((e) => ({ value: e, label: e })),
  ];
  const totalSelected = selected.size;

  return (
    <div className="flex min-h-full flex-col">
      <div className="flex w-full flex-1 flex-col gap-5 px-page-x pt-5 pb-6">
        <div className="flex flex-col gap-1">
          <Link href={backHref} className="flex w-fit items-center gap-1.5 text-13 text-secondary hover:text-primary">
            <ArrowLeft className="h-3.5 w-3.5" />
            Test runs
          </Link>
          <h1 className="text-20 font-semibold text-primary">
            {isEdit ? `Edit ${editing?.name ?? ""}` : "New test run"}
          </h1>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
          {/* details */}
          <section className="flex h-fit flex-col gap-4 rounded-lg border border-subtle p-4 lg:sticky lg:top-4">
            <div>
              <label className={labelClass} htmlFor="qa-run-name">
                Name
              </label>
              <input
                id="qa-run-name"
                className={inputClass}
                value={name}
                maxLength={255}
                placeholder="Regression 7"
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div>
              <label className={labelClass} htmlFor="qa-run-build">
                Build under test
              </label>
              <input
                id="qa-run-build"
                className={inputClass}
                value={build}
                placeholder="2.4.0 (311)"
                onChange={(e) => setBuild(e.target.value)}
              />
            </div>
            <div>
              <span className={labelClass}>Environment</span>
              {environments.length ? (
                <QaSelect value={environment} ariaLabel="Environment" onChange={setEnvironment} options={envOptions} />
              ) : (
                <input
                  className={inputClass}
                  value={environment}
                  aria-label="Environment"
                  onChange={(e) => setEnvironment(e.target.value)}
                />
              )}
            </div>
            {!isEdit && !!settings?.platforms?.length && (
              <div>
                <span className={labelClass}>Platforms</span>
                <div className="flex min-h-8 flex-wrap items-center gap-1.5">
                  {settings.platforms.map((platform) => {
                    const on = platforms.includes(platform);
                    return (
                      <button
                        key={platform}
                        type="button"
                        aria-pressed={on}
                        onClick={() =>
                          setPlatforms((list) => (on ? list.filter((p) => p !== platform) : [...list, platform]))
                        }
                        className={cn(
                          "rounded-full border px-2.5 py-1 text-12",
                          on
                            ? "border-accent-strong bg-accent-primary/10 text-accent-primary"
                            : "border-subtle text-secondary hover:bg-layer-1"
                        )}
                      >
                        {platform}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
            {!isEdit && (
              <div>
                <span className={labelClass}>Start from</span>
                <QaSelect
                  value={scope}
                  ariaLabel="Start from"
                  onChange={(v) => void applyScope(v as TQaRunScope)}
                  options={[
                    { value: "all", label: "All cases" },
                    ...(pastRuns.length ? [{ value: "not_passed", label: "Cases that did not pass" }] : []),
                    { value: "smoke", label: "Smoke set" },
                  ]}
                />
                {scope === "not_passed" && (
                  <div className="mt-2">
                    <QaSelect
                      value={sourceRunId ?? ""}
                      ariaLabel="In run"
                      prefix="In:"
                      onChange={(v) => {
                        setSourceRunId(v);
                        void applyScope("not_passed", v);
                      }}
                      options={pastRuns.map((r) => ({ value: r.id, label: r.name }))}
                    />
                  </div>
                )}
                <p className="mt-1 text-12 text-tertiary">Fills the selection; tick or untick cases after.</p>
              </div>
            )}
            {isEdit ? (
              <div>
                <span className={labelClass}>Status</span>
                <QaSelect
                  value={status}
                  ariaLabel="Status"
                  onChange={(v) => setStatus(v as TQaTestRun["status"])}
                  options={[
                    { value: "planned", label: "Planned" },
                    { value: "active", label: "Active" },
                    { value: "closed", label: "Closed (read-only)" },
                  ]}
                />
              </div>
            ) : (
              <label className="flex items-center gap-2 text-13 text-primary">
                <input type="checkbox" checked={startNow} onChange={(e) => setStartNow(e.target.checked)} />
                Start now
              </label>
            )}
          </section>

          {/* cases */}
          <section className="flex min-w-0 flex-col rounded-lg border border-subtle">
            <div className="flex flex-wrap items-center gap-3 border-b border-subtle px-4 py-3">
              <h2 className="text-14 font-semibold text-primary">Cases</h2>
              <span className="text-12 text-tertiary">
                {totalSelected.toLocaleString()} of {cases.length.toLocaleString()} in {chosenServices.length}{" "}
                {chosenServices.length === 1 ? "service" : "services"}
              </span>
              <div className="ml-auto flex items-center gap-2">
                <div className="flex items-center gap-1.5 rounded-md border border-subtle px-2 py-1">
                  <Search className="h-3.5 w-3.5 text-tertiary" />
                  <input
                    className="w-48 bg-transparent text-13 text-primary outline-none placeholder:text-placeholder"
                    placeholder="Search cases"
                    aria-label="Search cases"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </div>
                <Button variant="secondary" size="sm" onClick={() => setSelected(new Set(cases.map((c) => c.id)))}>
                  Select all
                </Button>
                <Button variant="secondary" size="sm" onClick={() => setSelected(new Set())}>
                  Clear
                </Button>
              </div>
            </div>
            <ul className="divide-y divide-subtle">
              {services.map((service) => {
                const all = byService[service.id] ?? [];
                const shown = all.filter(matches);
                if (term && !shown.length) return null;
                const count = all.filter((c) => selected.has(c.id)).length;
                const open = !!term || !!expanded[service.id];
                return (
                  <li key={service.id}>
                    <div className="flex items-center gap-2.5 px-4 py-2">
                      <TriCheckbox
                        label={`All cases of ${service.name}`}
                        checked={!!all.length && count === all.length}
                        partial={count > 0}
                        disabled={!all.length}
                        onChange={() =>
                          setMany(
                            all.map((c) => c.id),
                            count !== all.length
                          )
                        }
                      />
                      <button
                        type="button"
                        onClick={() => setExpanded((e) => ({ ...e, [service.id]: !e[service.id] }))}
                        className="flex min-w-0 flex-1 items-center gap-1.5 text-left text-13 font-medium text-primary"
                        aria-expanded={open}
                      >
                        {open ? (
                          <ChevronDown className="h-3.5 w-3.5 flex-shrink-0 text-tertiary" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5 flex-shrink-0 text-tertiary" />
                        )}
                        <span className="truncate">{service.name}</span>
                      </button>
                      <span className={cn("text-12 tabular-nums", count ? "text-primary" : "text-tertiary")}>
                        {count} / {all.length}
                      </span>
                      <div className="w-[200px] flex-shrink-0">
                        <MemberDropdown
                          projectId={projectId}
                          memberIds={qaMemberIds}
                          multiple
                          value={qa[service.id] ?? []}
                          onChange={(ids) => setQa((q) => ({ ...q, [service.id]: ids }))}
                          buttonVariant="border-with-text"
                          buttonClassName="w-full justify-start"
                          buttonContainerClassName="w-full"
                          placeholder="No QA yet"
                          showUserDetails
                        />
                      </div>
                    </div>
                    {open && (
                      <ul className="border-t border-subtle bg-layer-1/40">
                        {shown.map((c) => (
                          <li key={c.id}>
                            <label className="flex cursor-pointer items-center gap-2.5 py-1.5 pr-4 pl-11 text-13 hover:bg-layer-transparent-hover">
                              <TriCheckbox
                                label={`Include ${c.key}`}
                                checked={selected.has(c.id)}
                                onChange={() => toggleCase(c.id)}
                              />
                              <span className="w-16 flex-shrink-0 text-12 text-tertiary">{c.key}</span>
                              <span className="min-w-0 flex-1 truncate text-primary">{c.title}</span>
                              {c.is_smoke && (
                                <span className="rounded bg-layer-2 px-1.5 text-11 text-secondary">Smoke</span>
                              )}
                              <span className="w-20 flex-shrink-0 text-12">
                                <QaOptionBadge kind="severity" value={c.category} empty="" />
                              </span>
                            </label>
                          </li>
                        ))}
                        {!shown.length && (
                          <li className="py-2 pl-11 text-12 text-tertiary">No cases in this service.</li>
                        )}
                      </ul>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        </div>
      </div>

      <div className="sticky bottom-0 flex flex-wrap items-center justify-end gap-3 border-t border-subtle bg-surface-1 px-page-x py-3">
        {removedWithResults > 0 && (
          <span className="mr-auto text-12 text-warning-primary">
            {removedWithResults} unticked {removedWithResults === 1 ? "case has" : "cases have"} a result: it leaves the
            run with it.
          </span>
        )}
        <Link href={backHref}>
          <Button variant="secondary">Cancel</Button>
        </Link>
        <Button
          variant="primary"
          loading={saving}
          disabled={!name.trim() || (!isEdit && !totalSelected)}
          onClick={() => void submit()}
        >
          {isEdit ? "Save" : `Create run with ${totalSelected.toLocaleString()} cases`}
        </Button>
      </div>
    </div>
  );
});
