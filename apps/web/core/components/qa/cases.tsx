import { useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR, { useSWRConfig } from "swr";
import { Download, FolderPlus, Loader2, MoreHorizontal, PanelLeftOpen, Plus, Upload, X } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaService, TQaTestCase, TQaTestResult } from "@plane/types";
import { AlertModalCore, CustomMenu, Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// services
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
import { useProject } from "@/hooks/store/use-project";
import { useAppRouter } from "@/hooks/use-app-router";
import { qaService } from "@/services/qa.service";
// local imports
import { QA_TOOLBAR_SLOT_ID, useQaCompactHeader } from "./compact";
import { QaSelect } from "./select";
import { QaServiceNav } from "./service-nav";
import { QaCaseFormModal } from "./case-form-modal";
import { QaCountTiles, QaEmpty, QaResultPill, QaRunPicker } from "./common";
import { useQaModule } from "./module-context";
import { qaPath } from "./constants";
import { QaOptionBadge } from "./option-badge";
import { fileName, inputClass, qaToastError, qaToastSuccess, saveBlob } from "./helpers";
import { QaNameModal } from "./name-modal";
import {
  pickDefaultRun,
  qaKeys,
  useQaMembers,
  useQaPermissions,
  useQaResults,
  useQaRuns,
  useQaServices,
  useQaTrackerMemberIds,
} from "./use-qa";
import { useQaResultValues } from "./result-values";

type Props = { workspaceSlug: string; projectId: string };

type Row = { testCase: TQaTestCase; result?: TQaTestResult };

const RESULT_FILTERS: { value: string; label: string }[] = [
  { value: "", label: "All results" },
  { value: "not_run", label: "Not run" },
  { value: "failed", label: "Failed" },
  { value: "blocked", label: "Blocked" },
  { value: "passed", label: "Passed" },
];

/** Project → QA → Test cases: services on the left, their cases in the middle, the chosen case on the right. */
const SERVICES_LIST_KEY = "qa-services-list";

export const QaTestCases = observer(function QaTestCases(props: Props) {
  const { workspaceSlug, projectId } = props;
  const searchParams = useSearchParams();
  const router = useAppRouter();
  const { mutate: globalMutate } = useSWRConfig();
  const { isAdmin, canEdit } = useQaPermissions(workspaceSlug, projectId, "cases");
  // assigning QAs changes the run
  const { canEdit: canAssign } = useQaPermissions(workspaceSlug, projectId, "runs");
  const qaMemberIds = useQaTrackerMemberIds(workspaceSlug, projectId);
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const { module, refreshModules } = useQaModule();
  const { data: runs, mutate: mutateRuns } = useQaRuns(workspaceSlug, projectId, module?.id);
  const [runId, setRunId] = useState<string>();
  const run = runs?.find((r) => r.id === runId) ?? pickDefaultRun(runs);
  const {
    data: services,
    isLoading,
    mutate: mutateServices,
  } = useQaServices(workspaceSlug, projectId, module?.id, run?.id);
  const [serviceId, setServiceId] = useState<string | undefined>(searchParams.get("service") ?? undefined);
  const service = services?.find((s) => s.id === serviceId) ?? services?.[0];

  const { data: results, mutate: mutateResults } = useQaResults(workspaceSlug, projectId, run?.id, {
    service: service?.id,
  });
  // every case of the service, also those not in the chosen run (a new service, a case added later)
  const { data: plainCases, mutate: mutateCases } = useSWR(service ? `QA_CASES_${service.id}` : null, () =>
    qaService.listCases(workspaceSlug, projectId, service!.id)
  );

  const [resultFilter, setResultFilter] = useState("");
  const [search, setSearch] = useState("");
  const [caseModal, setCaseModal] = useState<{ open: boolean; data?: TQaTestCase }>({ open: false });
  const [serviceModal, setServiceModal] = useState(false);
  const [renamingService, setRenamingService] = useState<TQaService>();
  const [deletingService, setDeletingService] = useState<TQaService>();
  const [isDeletingService, setIsDeletingService] = useState(false);
  const [deleting, setDeleting] = useState<TQaTestCase>();
  const [isDeleting, setIsDeleting] = useState(false);

  const { kindOf } = useQaResultValues(workspaceSlug);
  const rows: Row[] = useMemo(() => {
    // with a run: each case with its result there; a case not in the run has none
    const byCase = new Map((results ?? []).map((r) => [r.case.id, r]));
    const all: Row[] =
      run && !plainCases
        ? (results ?? []).map((r) => ({ testCase: r.case, result: r }))
        : (plainCases ?? []).map((c) => ({ testCase: byCase.get(c.id)?.case ?? c, result: byCase.get(c.id) }));
    const term = search.trim().toLowerCase();
    return all.filter(({ testCase, result }) => {
      // the filters are kinds: a workspace's own values count where their "counts as" says
      if (resultFilter && kindOf(result?.result ?? "not_executed") !== resultFilter) return false;
      if (term && !testCase.title.toLowerCase().includes(term) && !testCase.key.toLowerCase().includes(term))
        return false;
      return true;
    });
  }, [run, results, plainCases, resultFilter, search, kindOf]);
  const notInRun =
    run && results && plainCases ? plainCases.filter((c) => !results.some((r) => r.case.id === c.id)) : [];
  const [addingToRun, setAddingToRun] = useState(false);
  const [confirmAdd, setConfirmAdd] = useState(false);
  // the "not in this run" bar, dismissed per run and service on this device
  const dismissKey = run && service ? `qa-not-in-run-${run.id}-${service.id}` : "";
  const [dismissed, setDismissed] = useState<Record<string, boolean>>({});
  const isDismissed =
    !!dismissKey &&
    (dismissed[dismissKey] || (typeof window !== "undefined" && window.localStorage.getItem(dismissKey) === "1"));

  const sections = useMemo(
    () => Object.fromEntries((service?.sections ?? []).map((s) => [s.id, s.name])),
    [service?.sections]
  );

  const refreshCounts = useCallback(() => {
    void mutateServices();
    void mutateRuns();
    if (run) void globalMutate(qaKeys.summary(run.id));
  }, [mutateServices, mutateRuns, globalMutate, run]);

  const [exporting, setExporting] = useState(false);
  // the services list folds to a thin rail; remembered on this device
  const [listOpen, setListOpen] = useState(
    () => typeof window === "undefined" || window.localStorage.getItem(SERVICES_LIST_KEY) !== "closed"
  );
  const { compact } = useQaCompactHeader();
  const [toolbarSlot, setToolbarSlot] = useState<HTMLElement | null>(null);
  // the tab bar's slot exists once the layout has drawn it
  useEffect(() => setToolbarSlot(document.getElementById(QA_TOOLBAR_SLOT_ID)), [compact]);
  const toggleList = (open: boolean) => {
    setListOpen(open);
    window.localStorage.setItem(SERVICES_LIST_KEY, open ? "open" : "closed");
  };
  const { getProjectById } = useProject();
  /** The module's test cases as a workbook: clean (before testing), or with a run's results (after). */
  const exportCases = async (withResults: boolean) => {
    setExporting(true);
    try {
      const exportRunId = withResults ? run?.id : undefined;
      const blob = await qaService.exportCases(workspaceSlug, projectId, module!.id, exportRunId);
      saveBlob(blob, fileName(getProjectById(projectId)?.name, module?.name, exportRunId ? run?.name : "Test cases"));
    } catch (error) {
      qaToastError(error, "Export failed");
    } finally {
      setExporting(false);
    }
  };

  // a case opens on its own page, recording in the chosen run
  const openCase = (caseId: string) =>
    router.push(qaPath(workspaceSlug, projectId, `cases/${caseId}${run ? `?run=${run.id}` : ""}`));

  const afterCaseSaved = () => {
    void mutateResults();
    void mutateCases();
    refreshCounts();
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    setIsDeleting(true);
    try {
      await qaService.deleteCase(workspaceSlug, projectId, deleting.id);
      setDeleting(undefined);
      afterCaseSaved();
    } catch (error) {
      qaToastError(error, "Not deleted");
    } finally {
      setIsDeleting(false);
    }
  };

  if (isLoading)
    return (
      <Loader className="flex gap-4 p-page-x py-5">
        <Loader.Item height="400px" width="240px" />
        <Loader.Item height="400px" width="100%" />
      </Loader>
    );

  const assignable = canAssign && !!run && run.status !== "closed";

  /** Give one case in the run to someone else. */
  const assignCase = async (caseId: string, qaId: string | null) => {
    if (!run) return;
    try {
      await qaService.updateResult(workspaceSlug, projectId, run.id, caseId, { assigned_qa_id: qaId });
      await Promise.all([mutateResults(), mutateServices()]);
    } catch (error) {
      qaToastError(error, "Not assigned");
    }
  };

  /** Put the service's cases that are not in the run into it. */
  const addToRun = async () => {
    if (!run || !service) return;
    setAddingToRun(true);
    try {
      await qaService.updateRun(workspaceSlug, projectId, run.id, {
        services: [
          {
            service_id: service.id,
            case_ids: (plainCases ?? []).map((c) => c.id),
            ...(results?.length ? {} : { assigned_qa_ids: service.qa_ids ?? [] }),
          },
        ],
      });
      await Promise.all([mutateResults(), mutateServices()]);
      qaToastSuccess(`Added to ${run.name}`, "Choose who tests them in the QA column.");
    } catch (error) {
      qaToastError(error, "Not added");
    } finally {
      setAddingToRun(false);
    }
    setConfirmAdd(false);
  };

  const toolbarActions = (
    <>
      {canEdit && !!services?.length && (
        <Button
          variant="primary"
          prependIcon={<Plus className="h-3.5 w-3.5" />}
          onClick={() => setCaseModal({ open: true })}
        >
          New test case
        </Button>
      )}
      {/* the less used actions, folded into one menu */}
      {((!!services?.length && module) || isAdmin || (canEdit && module)) && (
        <CustomMenu
          placement="bottom-end"
          closeOnSelect
          customButton={
            <span
              className="grid h-8 w-8 place-items-center rounded-md border border-subtle text-secondary hover:bg-layer-1"
              aria-label="More actions"
              title="More actions"
            >
              {exporting ? <Loader2 className="h-4 w-4 animate-spin" /> : <MoreHorizontal className="h-4 w-4" />}
            </span>
          }
        >
          {canEdit && module && (
            <CustomMenu.MenuItem onClick={() => setServiceModal(true)}>
              <span className="flex items-center gap-2">
                <FolderPlus className="h-3.5 w-3.5" />
                New service
              </span>
            </CustomMenu.MenuItem>
          )}
          {!!services?.length && module && (
            <CustomMenu.MenuItem onClick={() => void exportCases(false)}>
              <span className="flex items-center gap-2" title="Every case as written, with no results: before testing">
                <Download className="h-3.5 w-3.5" />
                Download test cases
              </span>
            </CustomMenu.MenuItem>
          )}
          {!!services?.length && module && run && (
            <CustomMenu.MenuItem onClick={() => void exportCases(true)}>
              <span
                className="flex items-center gap-2"
                title={`The cases with their results, remarks and QA in ${run.name}`}
              >
                <Download className="h-3.5 w-3.5" />
                Download with {run.name} results
              </span>
            </CustomMenu.MenuItem>
          )}
          {isAdmin && (
            <CustomMenu.MenuItem onClick={() => router.push(qaPath(workspaceSlug, projectId, "import"))}>
              <span className="flex items-center gap-2">
                <Upload className="h-3.5 w-3.5" />
                Import from Excel
              </span>
            </CustomMenu.MenuItem>
          )}
        </CustomMenu>
      )}
    </>
  );

  return (
    <div className="flex h-full min-h-0 flex-col">
      <QaCaseFormModal
        isOpen={caseModal.open}
        data={caseModal.data}
        onClose={() => setCaseModal({ open: false })}
        onSaved={(saved) => {
          afterCaseSaved();
          if (!caseModal.data) setServiceId(saved.service_id);
        }}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        services={services ?? []}
        defaultServiceId={service?.id}
      />
      <QaNameModal
        isOpen={!!renamingService}
        title="Rename service"
        label="Service name"
        initialValue={renamingService?.name ?? ""}
        submitLabel="Save"
        onClose={() => setRenamingService(undefined)}
        onSubmit={async (name) => {
          if (!renamingService) return;
          try {
            await qaService.updateService(workspaceSlug, projectId, renamingService.id, { name });
            await mutateServices();
          } catch (error) {
            qaToastError(error, "Not renamed");
            throw error;
          }
        }}
      />
      <AlertModalCore
        isOpen={!!deletingService}
        handleClose={() => !isDeletingService && setDeletingService(undefined)}
        handleSubmit={() => {
          if (!deletingService) return;
          setIsDeletingService(true);
          qaService
            .deleteService(workspaceSlug, projectId, deletingService.id)
            .then(async () => {
              if (serviceId === deletingService.id) setServiceId("");
              setDeletingService(undefined);
              await mutateServices();
              void refreshModules();
              return undefined;
            })
            .catch((e: unknown) => qaToastError(e, "Not deleted"))
            .finally(() => setIsDeletingService(false));
        }}
        isSubmitting={isDeletingService}
        title={`Delete ${deletingService?.name ?? ""}?`}
        content={
          <>
            Its {deletingService?.case_count ?? 0} test cases go too, with their results in open test runs. A service
            with results in a closed run cannot be deleted. This cannot be undone.
          </>
        }
        primaryButtonText={{ loading: "Deleting", default: "Delete" }}
        secondaryButtonText="Cancel"
      />
      <QaNameModal
        isOpen={serviceModal}
        title="New service"
        label="Service name"
        placeholder="Unlink Device"
        submitLabel="Add service"
        onClose={() => setServiceModal(false)}
        onSubmit={async (name) => {
          try {
            if (!module) return;
            const created = await qaService.createService(workspaceSlug, projectId, module.id, name);
            void refreshModules();
            await mutateServices();
            setServiceId(created.id);
          } catch (error) {
            qaToastError(error);
            throw error;
          }
        }}
      />
      <AlertModalCore
        isOpen={confirmAdd}
        handleClose={() => !addingToRun && setConfirmAdd(false)}
        handleSubmit={() => void addToRun()}
        isSubmitting={addingToRun}
        variant="primary"
        title={`Add ${notInRun.length} ${notInRun.length === 1 ? "case" : "cases"} of ${service?.name ?? ""} to ${run?.name ?? ""}?`}
        content={<>They join the run as Not run. Choose who tests them in the QA column.</>}
        primaryButtonText={{ loading: "Adding", default: "Add" }}
        secondaryButtonText="Cancel"
      />
      <AlertModalCore
        isOpen={!!deleting}
        handleClose={() => !isDeleting && setDeleting(undefined)}
        handleSubmit={() => void confirmDelete()}
        isSubmitting={isDeleting}
        title={`Delete ${deleting?.key ?? ""}?`}
        content={<>The case and its results in open test runs are removed. This cannot be undone.</>}
        primaryButtonText={{ loading: "Deleting", default: "Delete" }}
        secondaryButtonText="Cancel"
      />

      {compact && toolbarSlot ? (
        createPortal(
          <>
            {run && <QaRunPicker runs={runs} value={run.id} onChange={setRunId} label="" />}
            {toolbarActions}
          </>,
          toolbarSlot
        )
      ) : (
        <div className="flex flex-wrap items-center gap-3 border-b border-subtle px-page-x py-2.5">
          <div className="flex-1">
            {run ? (
              <QaRunPicker runs={runs} value={run.id} onChange={setRunId} label="Recording results in" />
            ) : (
              <span className="text-13 text-secondary">
                No test run yet.{" "}
                <Link className="text-accent-primary" href={qaPath(workspaceSlug, projectId, "runs")}>
                  Start one
                </Link>{" "}
                to record results.
              </span>
            )}
          </div>
          {toolbarActions}
        </div>
      )}

      {!services?.length ? (
        <div className="p-page-x py-6">
          {module ? (
            <QaEmpty title={`No test cases in ${module.name} yet`}>
              {isAdmin
                ? "Import this module's Excel workbook, or add a service and write cases here."
                : "Add a service first."}
            </QaEmpty>
          ) : (
            <QaEmpty title="No modules yet">
              A module holds one product area&apos;s test cases, like BPS or CPS. QA uses the project&apos;s modules:{" "}
              <Link className="text-accent-primary" href={`/${workspaceSlug}/projects/${projectId}/modules`}>
                create one in Modules
              </Link>
              , then add or import its test cases here.
            </QaEmpty>
          )}
        </div>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
          {listOpen ? (
            <QaServiceNav
              services={services}
              selectedId={service?.id}
              onSelect={setServiceId}
              onCollapse={() => toggleList(false)}
              nameOf={nameOf}
              hasRun={!!run}
              onRename={canEdit ? setRenamingService : undefined}
              onDelete={canEdit ? setDeletingService : undefined}
            />
          ) : (
            <aside className="flex flex-shrink-0 items-center gap-2 border-b border-subtle px-3 py-2 lg:w-10 lg:flex-col lg:border-r lg:border-b-0 lg:px-0 lg:py-3">
              <button
                type="button"
                onClick={() => toggleList(true)}
                className="grid h-6 w-6 place-items-center rounded text-tertiary hover:bg-layer-1 hover:text-primary"
                aria-label="Show services"
                title={`Services (${services.length})`}
              >
                <PanelLeftOpen className="h-3.5 w-3.5" />
              </button>
              <span className="truncate text-11 text-tertiary lg:[writing-mode:vertical-rl]">{service?.name}</span>
            </aside>
          )}

          <section className="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto px-page-x py-4">
            {service && <h2 className="text-15 font-semibold text-primary">{service.name}</h2>}
            {run && service && notInRun.length > 0 && !isDismissed && (
              <div className="flex flex-wrap items-center gap-3 rounded-lg border border-warning-subtle bg-warning-subtle/40 px-4 py-2.5 text-13">
                <span className="min-w-0 flex-1 text-primary">
                  {notInRun.length === plainCases?.length
                    ? `${service.name} isn't in ${run.name} yet.`
                    : `${notInRun.length} ${notInRun.length === 1 ? "case isn't" : "cases aren't"} in ${run.name} yet.`}
                </span>
                {assignable && (
                  <Button size="sm" variant="primary" loading={addingToRun} onClick={() => setConfirmAdd(true)}>
                    Add to {run.name}
                  </Button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    window.localStorage.setItem(dismissKey, "1");
                    setDismissed((d) => ({ ...d, [dismissKey]: true }));
                  }}
                  className="grid h-7 w-7 place-items-center rounded-md text-tertiary hover:bg-layer-1 hover:text-primary"
                  aria-label="Dismiss"
                  title="Dismiss"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
            {run && <QaCountTiles counts={service?.counts} compact={compact} />}
            <div className="flex flex-wrap items-center gap-2">
              <input
                className={cn(inputClass, "max-w-xs")}
                placeholder="Search by title or TC number"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label="Search test cases"
              />
              {run && (
                <QaSelect
                  variant="inline"
                  ariaLabel="Filter by result"
                  value={resultFilter}
                  onChange={setResultFilter}
                  options={RESULT_FILTERS}
                />
              )}
              <span className="text-12 text-tertiary">{rows.length} cases</span>
            </div>
            <div className="overflow-x-auto rounded-lg border border-subtle">
              <table className="w-full min-w-[560px] border-collapse text-13">
                <thead>
                  <tr className="bg-layer-1 text-left text-11 font-semibold text-tertiary">
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">Title</th>
                    <th className="px-3 py-2">Category</th>
                    <th className="px-3 py-2">Auto</th>
                    {run && <th className="px-3 py-2">QA</th>}
                    {run && <th className="px-3 py-2">Result</th>}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, i) => {
                    const sectionId = row.testCase.section_id;
                    const showSection = sectionId && sectionId !== rows[i - 1]?.testCase.section_id;
                    return [
                      showSection ? (
                        <tr key={`section-${row.testCase.id}`} className="bg-layer-1">
                          <td colSpan={run ? 6 : 4} className="px-3 py-1.5 text-12 font-semibold text-secondary">
                            {sections[sectionId] ?? "Section"}
                          </td>
                        </tr>
                      ) : null,
                      <tr
                        key={row.testCase.id}
                        onClick={() => openCase(row.testCase.id)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            openCase(row.testCase.id);
                          }
                        }}
                        tabIndex={0}
                        aria-label={`Open ${row.testCase.key} ${row.testCase.title}`}
                        className="cursor-pointer border-t border-subtle hover:bg-layer-transparent-hover focus:bg-layer-transparent-hover focus:outline-none"
                      >
                        <td className="px-3 py-2 text-12 whitespace-nowrap text-tertiary">{row.testCase.key}</td>
                        <td className="px-3 py-2 text-primary">{row.testCase.title}</td>
                        <td className="px-3 py-2 text-12 text-secondary">
                          <QaOptionBadge kind="severity" value={row.testCase.category} empty="" />
                        </td>
                        <td className="px-3 py-2 text-12 text-secondary">{row.testCase.automation ? "Yes" : "No"}</td>
                        {run && (
                          <td
                            className="px-3 py-1 text-12 whitespace-nowrap text-secondary"
                            onClick={(e) => e.stopPropagation()}
                            onKeyDown={(e) => e.stopPropagation()}
                          >
                            {assignable && row.result ? (
                              <MemberDropdown
                                projectId={projectId}
                                memberIds={qaMemberIds}
                                multiple={false}
                                value={row.result.assigned_qa_id}
                                onChange={(id: string | null) => void assignCase(row.testCase.id, id)}
                                buttonVariant="transparent-with-text"
                                placeholder="No QA"
                                showUserDetails
                              />
                            ) : (
                              nameOf(row.result?.assigned_qa_id)
                            )}
                          </td>
                        )}
                        {run && (
                          <td className="px-3 py-2">
                            {row.result ? (
                              <QaResultPill result={row.result.result} />
                            ) : (
                              <span className="rounded border border-dashed border-subtle px-1.5 py-0.5 text-11 text-tertiary">
                                Not in this run
                              </span>
                            )}
                          </td>
                        )}
                      </tr>,
                    ];
                  })}
                </tbody>
              </table>
              {!rows.length && (
                <p className="p-6 text-center text-13 text-tertiary">
                  {search || resultFilter ? "No cases match." : "No cases in this service yet."}
                </p>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
});
