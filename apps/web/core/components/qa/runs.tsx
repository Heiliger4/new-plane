import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSWRConfig } from "swr";
import { Plus } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaRunScope, TQaTestRun } from "@plane/types";
import { AlertModalCore, CustomMenu, Loader } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// services
import { useProject } from "@/hooks/store/use-project";
import { useAppRouter } from "@/hooks/use-app-router";
import { qaService } from "@/services/qa.service";
// local imports
import { QaEmpty, QaResultBar, QaRunStatusBadge } from "./common";
import { useQaModule } from "./module-context";
import { qaPath } from "./constants";
import { fileName, qaToastError, saveBlob } from "./helpers";
import { qaKeys, useQaMembers, useQaPermissions, useQaRuns } from "./use-qa";

type Props = { workspaceSlug: string; projectId: string };

const SCOPE_LABEL: Record<TQaRunScope, string> = {
  all: "All cases",
  not_passed: "Not-passed cases",
  smoke: "Smoke set",
};

function RunCard(props: {
  run: TQaTestRun;
  workspaceSlug: string;
  projectId: string;
  qaNames: string;
  canEdit: boolean;
  isAdmin: boolean;
  onChangeStatus: (status: TQaTestRun["status"]) => void;
  onEdit: () => void;
  onDelete: () => void;
  onExport: () => void;
}) {
  const { run, workspaceSlug, projectId, canEdit, isAdmin } = props;
  const c = run.counts;
  const dates =
    run.status === "closed" && run.started_at
      ? `${renderFormattedDate(run.started_at)} – ${renderFormattedDate(run.closed_at ?? run.started_at)}`
      : run.started_at
        ? `Started ${renderFormattedDate(run.started_at)}`
        : `Created ${renderFormattedDate(run.created_at)}`;
  return (
    <article
      className={cn(
        "flex flex-col gap-2.5 rounded-lg border p-4",
        run.status === "active" ? "border-accent-strong" : "border-subtle"
      )}
    >
      <div className="flex flex-wrap items-center gap-2.5">
        <h2 className="text-14 font-semibold text-primary">{run.name}</h2>
        <QaRunStatusBadge status={run.status} />
        <span className="flex-1 text-12 text-tertiary">
          {[dates, run.build, run.environment].filter(Boolean).join(" · ")}
        </span>
        <Link href={qaPath(workspaceSlug, projectId, run.status === "closed" ? "" : "cases")}>
          <Button variant="secondary" size="sm">
            {run.status === "closed" ? "Overview" : "Record results"}
          </Button>
        </Link>
        {(canEdit || isAdmin) && (
          <CustomMenu ellipsis placement="bottom-end" closeOnSelect>
            {run.status !== "closed" && canEdit && (
              <CustomMenu.MenuItem onClick={props.onEdit}>Edit run</CustomMenu.MenuItem>
            )}
            {run.status === "planned" && canEdit && (
              <CustomMenu.MenuItem onClick={() => props.onChangeStatus("active")}>Start run</CustomMenu.MenuItem>
            )}
            {run.status !== "closed" && canEdit && (
              <CustomMenu.MenuItem onClick={() => props.onChangeStatus("closed")}>Close run</CustomMenu.MenuItem>
            )}
            {run.status === "closed" && isAdmin && (
              <CustomMenu.MenuItem onClick={() => props.onChangeStatus("active")}>Reopen run</CustomMenu.MenuItem>
            )}
            <CustomMenu.MenuItem onClick={props.onExport}>Export to Excel</CustomMenu.MenuItem>
            {isAdmin && (
              <CustomMenu.MenuItem onClick={props.onDelete}>
                <span className="text-danger-primary">Delete run</span>
              </CustomMenu.MenuItem>
            )}
          </CustomMenu>
        )}
      </div>
      <QaResultBar counts={c} />
      <div className="flex flex-wrap gap-4 text-12">
        <span>
          <strong>{(c?.total ?? 0).toLocaleString()}</strong> <span className="text-tertiary">cases</span>
        </span>
        <span>
          <strong>{c?.executed_pct ?? 0}%</strong> <span className="text-tertiary">executed</span>
        </span>
        <span className="text-success-primary">
          <strong>{(c?.passed ?? 0).toLocaleString()}</strong> passed
        </span>
        <span className="text-danger-primary">
          <strong>{c?.failed ?? 0}</strong> failed
        </span>
        <span className="text-warning-primary">
          <strong>{c?.blocked ?? 0}</strong> blocked
        </span>
        <span className="text-tertiary">
          <strong>{c?.not_run ?? 0}</strong> not run
        </span>
        <span className="flex-1 text-right text-tertiary">
          {SCOPE_LABEL[run.scope]}
          {props.qaNames ? ` · QA: ${props.qaNames}` : ""}
        </span>
      </div>
    </article>
  );
}

/** Project → QA → Test runs: each testing round keeps its own results. */
export const QaTestRuns = observer(function QaTestRuns(props: Props) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const { mutate: globalMutate } = useSWRConfig();
  const { getProjectById } = useProject();
  const { isAdmin, canEdit } = useQaPermissions(workspaceSlug, projectId, "runs");
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const { module } = useQaModule();
  const { data: runs, isLoading, mutate: mutateRuns } = useQaRuns(workspaceSlug, projectId, module?.id);
  const [deleting, setDeleting] = useState<TQaTestRun>();
  const [isDeleting, setIsDeleting] = useState(false);

  const changeStatus = async (run: TQaTestRun, status: TQaTestRun["status"]) => {
    try {
      await qaService.updateRun(workspaceSlug, projectId, run.id, { status });
      await mutateRuns();
      void globalMutate(qaKeys.summary(run.id));
    } catch (error) {
      qaToastError(error);
    }
  };

  const exportRun = async (run: TQaTestRun) => {
    try {
      saveBlob(
        await qaService.exportCases(workspaceSlug, projectId, run.module_id, run.id),
        fileName(getProjectById(projectId)?.name, module?.name, run.name)
      );
    } catch (error) {
      qaToastError(error, "Export failed");
    }
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    setIsDeleting(true);
    try {
      await qaService.deleteRun(workspaceSlug, projectId, deleting.id);
      setDeleting(undefined);
      await mutateRuns();
    } catch (error) {
      qaToastError(error, "Not deleted");
    } finally {
      setIsDeleting(false);
    }
  };

  if (isLoading)
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="110px" />
        <Loader.Item height="110px" />
      </Loader>
    );

  return (
    <div className="flex flex-col gap-4 px-page-x py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-14 font-semibold text-primary">Test runs{module ? ` · ${module.name}` : ""}</h2>
        {canEdit && module && (
          <Button
            variant="primary"
            prependIcon={<Plus className="h-3.5 w-3.5" />}
            onClick={() => router.push(qaPath(workspaceSlug, projectId, "runs/new"))}
          >
            New test run
          </Button>
        )}
      </div>
      <AlertModalCore
        isOpen={!!deleting}
        handleClose={() => !isDeleting && setDeleting(undefined)}
        handleSubmit={() => void confirmDelete()}
        isSubmitting={isDeleting}
        title={`Delete ${deleting?.name ?? ""}?`}
        content={<>All results and evidence recorded in this run are removed. This cannot be undone.</>}
        primaryButtonText={{ loading: "Deleting", default: "Delete" }}
        secondaryButtonText="Cancel"
      />

      <section className="flex min-w-0 flex-col gap-3" aria-label="Test runs">
        {runs?.length ? (
          runs.map((run) => (
            <RunCard
              key={run.id}
              run={run}
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              qaNames={run.qa_ids.map(nameOf).join(", ")}
              canEdit={canEdit}
              isAdmin={isAdmin}
              onChangeStatus={(status) => void changeStatus(run, status)}
              onEdit={() => router.push(qaPath(workspaceSlug, projectId, `runs/${run.id}/edit`))}
              onDelete={() => setDeleting(run)}
              onExport={() => void exportRun(run)}
            />
          ))
        ) : (
          <QaEmpty title="No test runs yet">A run is one testing round, like Regression 6 or Smoke 12.</QaEmpty>
        )}
        <p className="text-12 text-tertiary">A closed run is read-only. Its numbers are what that round reports.</p>
      </section>
    </div>
  );
});
