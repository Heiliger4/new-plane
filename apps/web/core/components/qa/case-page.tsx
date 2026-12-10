import { useCallback, useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR, { useSWRConfig } from "swr";
import { ArrowLeft, ChevronLeft, ChevronRight } from "lucide-react";
// plane imports
import type { TQaResult, TQaTestCase } from "@plane/types";
import { AlertModalCore, Loader } from "@plane/ui";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaCaseFormModal } from "./case-form-modal";
import { QaCasePanel } from "./case-panel";
import { QaEmpty } from "./common";
import { qaPath } from "./constants";
import { useQaResultValues } from "./result-values";
import { qaToastError } from "./helpers";
import { useQaModule } from "./module-context";
import {
  pickDefaultRun,
  qaKeys,
  useQaPermissions,
  useQaResults,
  useQaRuns,
  useQaServices,
  useQaSettings,
} from "./use-qa";

type Props = { workspaceSlug: string; projectId: string; caseId: string };

const isTyping = (target: EventTarget | null) =>
  target instanceof HTMLElement &&
  (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) || target.isContentEditable);

/**
 * Project → QA → Test cases → one case, on its own page: the case, its result in the run, and big Previous / Next
 * buttons that walk the cases of its service in the run's order. ?run= picks the run.
 */
export const QaCasePage = observer(function QaCasePage(props: Props) {
  const { workspaceSlug, projectId, caseId } = props;
  const router = useAppRouter();
  const searchParams = useSearchParams();
  const { mutate: globalMutate } = useSWRConfig();
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "cases");
  const { module, setModuleId } = useQaModule();
  const { data: settings } = useQaSettings(workspaceSlug, projectId);
  const { values: resultValues } = useQaResultValues(workspaceSlug);
  const { data: runs } = useQaRuns(workspaceSlug, projectId, module?.id);
  const runParam = searchParams.get("run") ?? undefined;
  const run = runs?.find((r) => r.id === runParam) ?? pickDefaultRun(runs);
  const {
    data: testCase,
    error,
    mutate: mutateCase,
  } = useSWR(qaKeys.case(caseId), () => qaService.getCase(workspaceSlug, projectId, caseId));
  const { data: services } = useQaServices(workspaceSlug, projectId, module?.id, run?.id);
  const { data: results, mutate: mutateResults } = useQaResults(
    workspaceSlug,
    projectId,
    run?.id,
    { service: testCase?.service_id },
    !!testCase
  );
  const { data: plainCases } = useSWR(!run && testCase ? `QA_CASES_${testCase.service_id}` : null, () =>
    qaService.listCases(workspaceSlug, projectId, testCase!.service_id)
  );
  // a case opened from elsewhere (an issue, a link) shows in its own module, with that module's runs
  useEffect(() => {
    if (testCase?.module_id && module && module.id !== testCase.module_id) setModuleId(testCase.module_id);
  }, [testCase?.module_id, module, setModuleId]);
  const [editing, setEditing] = useState<TQaTestCase>();
  const [deleting, setDeleting] = useState<TQaTestCase>();
  const [isDeleting, setIsDeleting] = useState(false);

  const order = run ? (results ?? []).map((r) => r.case) : (plainCases ?? []);
  const index = order.findIndex((c) => c.id === caseId);
  const prev = index > 0 ? order[index - 1] : undefined;
  const next = index >= 0 && index < order.length - 1 ? order[index + 1] : undefined;
  const row = results?.find((r) => r.case.id === caseId);
  const service = services?.find((s) => s.id === testCase?.service_id);

  const go = useCallback(
    (target: TQaTestCase | undefined) => {
      if (target) router.push(qaPath(workspaceSlug, projectId, `cases/${target.id}${run ? `?run=${run.id}` : ""}`));
    },
    [router, workspaceSlug, projectId, run]
  );

  const record = useCallback(
    async (id: string, data: { result?: TQaResult; remark?: string }) => {
      if (!run) return;
      try {
        const updated = await qaService.updateResult(workspaceSlug, projectId, run.id, id, data);
        await mutateResults((list) => list?.map((r) => (r.case.id === id ? updated : r)), { revalidate: false });
        void globalMutate(qaKeys.summary(run.id));
        void globalMutate((key) => typeof key === "string" && key.startsWith(`QA_SERVICES_${projectId}`));
      } catch (e) {
        qaToastError(e);
      }
    },
    [run, workspaceSlug, projectId, mutateResults, globalMutate]
  );

  // keyboard: ← → move, a result's letter records it
  const canRecord = canEdit && !!run && run.status !== "closed" && !!row;
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (isTyping(event.target) || event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key === "ArrowRight") return go(next);
      if (event.key === "ArrowLeft") return go(prev);
      const option = resultValues.find((r) => r.shortcut && r.shortcut === event.key.toLowerCase());
      if (option && canRecord) {
        event.preventDefault();
        void record(caseId, { result: option.key });
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, next, prev, canRecord, record, caseId, resultValues]);

  const backHref = `${qaPath(workspaceSlug, projectId, "cases")}${testCase ? `?service=${testCase.service_id}` : ""}`;

  if (error)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="Test case not found">
          <Link className="text-accent-primary" href={qaPath(workspaceSlug, projectId, "cases")}>
            Back to Test cases
          </Link>
        </QaEmpty>
      </div>
    );
  if (!testCase)
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="60px" />
        <Loader.Item height="360px" />
      </Loader>
    );

  return (
    <div className="flex min-h-full flex-col">
      <QaCaseFormModal
        isOpen={!!editing}
        data={editing}
        onClose={() => setEditing(undefined)}
        onSaved={() => {
          void mutateCase();
          void mutateResults();
        }}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        services={services ?? []}
        defaultServiceId={testCase.service_id}
      />
      <AlertModalCore
        isOpen={!!deleting}
        handleClose={() => !isDeleting && setDeleting(undefined)}
        handleSubmit={() => {
          if (!deleting) return;
          setIsDeleting(true);
          qaService
            .deleteCase(workspaceSlug, projectId, deleting.id)
            .then(() => {
              setDeleting(undefined);
              router.push(backHref);
              return undefined;
            })
            .catch((e: unknown) => qaToastError(e, "Not deleted"))
            .finally(() => setIsDeleting(false));
        }}
        isSubmitting={isDeleting}
        title={`Delete ${deleting?.key ?? ""}?`}
        content={<>The case and its results in open test runs are removed. This cannot be undone.</>}
        primaryButtonText={{ loading: "Deleting", default: "Delete" }}
        secondaryButtonText="Cancel"
      />

      <div className="flex w-full flex-1 flex-col px-page-x pt-5">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-4">
          <Link href={backHref} className="flex w-fit items-center gap-1.5 text-13 text-secondary hover:text-primary">
            <ArrowLeft className="h-3.5 w-3.5" />
            {service ? service.name : (testCase.service_name ?? "Test cases")}
          </Link>
          <div className="flex items-center gap-2">
            {index >= 0 && (
              <span className="text-12 text-tertiary tabular-nums">
                {index + 1} of {order.length}
              </span>
            )}
          </div>
        </div>
        <div className="-mx-4">
          <QaCasePanel
            key={caseId}
            variant="page"
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            caseId={caseId}
            run={run}
            row={row}
            canEdit={canEdit}
            jamEnabled={settings?.evidence_jam_enabled ?? true}
            onRecord={record}
            onCaseChanged={() => {
              void mutateResults();
              void mutateCase();
            }}
            onEdit={(c) => setEditing(c)}
            onDelete={(c) => setDeleting(c)}
          />
        </div>
      </div>

      {/* big previous / next, as the ← → keys do */}
      <div className="sticky bottom-0 border-t border-subtle bg-surface-1">
        <div className="grid w-full grid-cols-2 gap-3 px-page-x py-3">
          <button
            type="button"
            disabled={!prev}
            onClick={() => go(prev)}
            className="group flex min-w-0 items-center gap-3 rounded-lg border border-subtle px-4 py-3 text-left transition-colors hover:bg-layer-1 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <span className="grid h-9 w-9 flex-shrink-0 place-items-center rounded-full bg-layer-2 text-secondary group-hover:text-primary">
              <ChevronLeft className="h-5 w-5" />
            </span>
            <span className="min-w-0">
              <span className="flex items-center gap-1.5 text-11 text-tertiary">
                Previous{prev ? ` · ${prev.key}` : ""}
                <kbd className="rounded border border-subtle px-1 text-10">←</kbd>
              </span>
              <span className="block truncate text-14 font-medium text-primary">{prev?.title ?? "First case"}</span>
            </span>
          </button>
          <button
            type="button"
            disabled={!next}
            onClick={() => go(next)}
            className="group flex min-w-0 items-center justify-end gap-3 rounded-lg border border-accent-strong bg-accent-subtle px-4 py-3 text-right transition-colors hover:bg-accent-subtle-hover disabled:cursor-not-allowed disabled:border-subtle disabled:bg-transparent disabled:opacity-40"
          >
            <span className="min-w-0">
              <span className="flex items-center justify-end gap-1.5 text-11 text-tertiary">
                <kbd className="rounded border border-subtle px-1 text-10">→</kbd>
                Next{next ? ` · ${next.key}` : ""}
              </span>
              <span className="block truncate text-14 font-medium text-primary">{next?.title ?? "Last case"}</span>
            </span>
            <span className="grid h-9 w-9 flex-shrink-0 place-items-center rounded-full bg-accent-primary text-on-color">
              <ChevronRight className="h-5 w-5" />
            </span>
          </button>
        </div>
      </div>
    </div>
  );
});
