import { useRef, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Inbox, Upload } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { cn } from "@plane/utils";
// components
import { qaErrorMessage, qaToastError, qaToastSuccess, saveBlob } from "@/components/qa/helpers";
import { useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import type {
  TWorkItemImportAction,
  TWorkItemImportPreview,
  TWorkItemImportResult,
} from "@/services/issue/work_item_import.service";
import { workItemImportService } from "@/services/issue/work_item_import.service";

const COLUMN_LABELS: Record<string, string> = {
  id: "ID",
  title: "Title",
  description: "Description",
  priority: "Priority",
  assignees: "Assignees",
  labels: "Labels",
  start_date: "Start date",
  target_date: "Due date",
  parent: "Parent ID",
};

const ACTIONS: Record<TWorkItemImportAction, { label: string; tone: string }> = {
  create: { label: "New", tone: "bg-success-subtle text-success-primary" },
  update: { label: "Update", tone: "bg-accent-primary/10 text-accent-primary" },
  unchanged: { label: "No change", tone: "bg-layer-2 text-tertiary" },
  error: { label: "Problem", tone: "bg-danger-subtle text-danger-primary" },
};

type TFilter = "all" | TWorkItemImportAction;

/**
 * Project → Work items → Import from Excel. Rows without an ID become new work items, always in the Backlog; rows with
 * an ID update that work item (only the filled-in cells). Nothing is saved until Import.
 */
export const WorkItemImport = observer(function WorkItemImport(props: { workspaceSlug: string; projectId: string }) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const { getProjectById } = useProject();
  const project = getProjectById(projectId);
  const { canImportWorkItems, isLoaded } = useFeaturePermissions(workspaceSlug);
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<TWorkItemImportPreview>();
  const [error, setError] = useState<string>();
  const [reading, setReading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [done, setDone] = useState<TWorkItemImportResult>();
  const [downloading, setDownloading] = useState<"empty" | "items" | null>(null);
  const [hasTemplate, setHasTemplate] = useState(false);
  const [over, setOver] = useState(false);
  const [filter, setFilter] = useState<TFilter>("all");
  const listPath = `/${workspaceSlug}/projects/${projectId}/issues`;

  if (isLoaded && !canImportWorkItems)
    return (
      <div className="mx-auto flex max-w-lg flex-col items-center gap-2 px-page-x py-16 text-center">
        <FileSpreadsheet className="h-10 w-10 text-tertiary" />
        <h2 className="text-16 font-semibold text-primary">Your teamspace can&apos;t import work items</h2>
        <p className="text-13 text-secondary">Ask an admin to allow it in Settings › Teamspaces › Permissions.</p>
        <Link href={listPath} className="mt-2 text-13 text-accent-primary hover:underline">
          Back to work items
        </Link>
      </div>
    );

  const download = async (withItems: boolean) => {
    setDownloading(withItems ? "items" : "empty");
    try {
      const blob = await workItemImportService.downloadTemplate(workspaceSlug, projectId, withItems);
      const name = project?.identifier ?? "Project";
      saveBlob(blob, `${name} ${withItems ? "work items" : "import template"}.xlsx`);
      setHasTemplate(true);
    } catch (e) {
      qaToastError(e, "Not downloaded");
    } finally {
      setDownloading(null);
    }
  };

  const choose = async (picked: File | undefined) => {
    if (!picked) return;
    setFile(picked);
    setPreview(undefined);
    setDone(undefined);
    setError(undefined);
    setFilter("all");
    setReading(true);
    try {
      setPreview(await workItemImportService.preview(workspaceSlug, projectId, picked));
    } catch (e) {
      setError(qaErrorMessage(e, "The file could not be read."));
    } finally {
      setReading(false);
    }
  };

  const runImport = async () => {
    if (!file) return;
    setImporting(true);
    setError(undefined);
    try {
      const result = await workItemImportService.run(workspaceSlug, projectId, file);
      setDone(result);
      qaToastSuccess(
        "Import finished",
        `${result.created.length} added to the Backlog, ${result.updated.length} updated.`
      );
    } catch (e) {
      setError(qaErrorMessage(e, "The import did not finish."));
    } finally {
      setImporting(false);
    }
  };

  const counts = preview?.counts;
  const toApply = (counts?.create ?? 0) + (counts?.update ?? 0);
  const rows = preview?.rows.filter((row) => filter === "all" || row.action === filter) ?? [];
  const step = done ? 4 : preview ? 3 : hasTemplate ? 2 : 1;

  return (
    <div className="mx-auto flex w-full max-w-[1160px] flex-col gap-4 px-page-x py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-13 text-secondary">
          <Link className="hover:underline" href={listPath}>
            Work items
          </Link>{" "}
          › <span className="font-medium text-primary">Import from Excel</span>
        </div>
        <ol className="flex gap-2 text-12" aria-label="Steps">
          {["Template", "Upload", "Check", "Import"].map((label, i) => (
            <li
              key={label}
              className={cn(
                "font-semibold",
                i + 1 < step ? "text-success-primary" : i + 1 === step ? "text-accent-primary" : "text-tertiary"
              )}
            >
              {i + 1 < step ? "✓ " : ""}
              {i + 1} {label}
              {i < 3 && <span className="ml-2 text-tertiary">›</span>}
            </li>
          ))}
        </ol>
      </div>

      <div className="flex items-center gap-2.5 rounded-lg border border-subtle bg-layer-1 px-3 py-2 text-12 text-secondary">
        <Inbox className="h-4 w-4 flex-shrink-0 text-accent-primary" />
        <span>
          New work items always go to the <strong className="text-primary">Backlog</strong>. Rows with an ID update that
          work item; its state, cycle, module and release never change.
        </span>
      </div>

      <input
        ref={inputRef}
        type="file"
        accept=".xlsx,.xlsm,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
        className="hidden"
        onChange={(e) => {
          void choose(e.target.files?.[0]);
          e.target.value = "";
        }}
      />

      {!preview && !done && (
        <>
          <section
            className="flex flex-wrap items-center gap-4 rounded-lg border border-subtle p-4"
            aria-label="Template"
          >
            <FileSpreadsheet className="h-9 w-9 flex-shrink-0 text-success-primary" />
            <div className="min-w-[240px] flex-1">
              <div className="text-14 font-semibold text-primary">1. Get the sheet</div>
              <p className="text-12 text-secondary">
                The empty template for new work items, or this project&apos;s work items to edit and import back.
              </p>
              <label className="mt-2 flex items-center gap-2 text-12 text-secondary">
                <input type="checkbox" checked={hasTemplate} onChange={(e) => setHasTemplate(e.target.checked)} />I
                already have a filled-in sheet
              </label>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                loading={downloading === "items"}
                prependIcon={<Download className="h-3.5 w-3.5" />}
                onClick={() => void download(true)}
              >
                Current work items
              </Button>
              <Button
                variant={hasTemplate ? "secondary" : "primary"}
                loading={downloading === "empty"}
                prependIcon={<Download className="h-3.5 w-3.5" />}
                onClick={() => void download(false)}
              >
                Empty template
              </Button>
            </div>
          </section>

          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            onDragOver={(e) => {
              if (!hasTemplate) return;
              e.preventDefault();
              setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setOver(false);
              if (hasTemplate) void choose(e.dataTransfer.files?.[0]);
            }}
            disabled={reading || !hasTemplate}
            title={hasTemplate ? undefined : "Get the sheet first"}
            className={cn(
              "flex flex-col items-center gap-2 rounded-lg border border-dashed p-10 text-center hover:bg-layer-transparent-hover disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-transparent",
              over ? "border-accent-strong bg-accent-primary/5" : "border-subtle"
            )}
          >
            <Upload className="h-8 w-8 text-tertiary" />
            <span className="text-14 font-medium text-primary">
              {reading ? "Reading the sheet…" : "2. Upload the filled-in sheet (.xlsx or .csv)"}
            </span>
            <span className="max-w-md text-12 text-secondary">
              {hasTemplate
                ? "Drop it here or click. You check every row before anything is saved."
                : "Get the sheet first."}
            </span>
          </button>
        </>
      )}

      {error && (
        <div className="rounded-md border border-danger-subtle bg-danger-subtle px-3 py-2 text-13 text-danger-primary">
          {error}
        </div>
      )}

      {done && (
        <div className="flex flex-col gap-3 rounded-lg border border-success-subtle bg-success-subtle p-4 text-13">
          <strong className="flex items-center gap-2 text-success-primary">
            <CheckCircle2 className="h-4 w-4" /> Import finished
          </strong>
          <span className="text-primary">
            {done.created.length} added to the Backlog · {done.updated.length} updated
            {done.unchanged ? ` · ${done.unchanged} unchanged` : ""}
            {done.skipped ? ` · ${done.skipped} left out with problems` : ""}
          </span>
          {done.failed.length > 0 && (
            <ul className="flex flex-col gap-1 text-12 text-danger-primary">
              {done.failed.map((f) => (
                <li key={f.row}>
                  Row {f.row}: {f.error}
                </li>
              ))}
            </ul>
          )}
          <div className="flex gap-2">
            <Button variant="primary" onClick={() => router.push(listPath)}>
              Go to work items
            </Button>
            <Button
              variant="secondary"
              onClick={() => {
                setDone(undefined);
                setPreview(undefined);
                setFile(undefined);
              }}
            >
              Import another file
            </Button>
          </div>
        </div>
      )}

      {preview && counts && !done && (
        <>
          <div className="flex flex-wrap items-center gap-4 rounded-lg border border-subtle p-4">
            <FileSpreadsheet className="h-9 w-9 text-success-primary" />
            <div className="min-w-[200px] flex-1">
              <div className="text-14 font-semibold text-primary">{file?.name}</div>
              <div className="text-12 text-tertiary">
                {preview.rows.length.toLocaleString()} rows · columns:{" "}
                {preview.columns.map((column) => COLUMN_LABELS[column] ?? column).join(", ")}
              </div>
            </div>
            <div className="flex flex-wrap gap-5 text-12">
              <Stat value={counts.create} label="new, to Backlog" />
              <Stat value={counts.update} label="updates" />
              <Stat value={counts.unchanged} label="no change" />
              <Stat value={counts.error} label="problems" warn={counts.error > 0} />
            </div>
            <Button variant="secondary" onClick={() => inputRef.current?.click()}>
              Choose another file
            </Button>
          </div>

          {(preview.ignored_columns.length > 0 || preview.too_many_rows || !preview.backlog) && (
            <div className="flex flex-col gap-1 rounded-lg border border-warning-subtle bg-warning-subtle px-3 py-2 text-12 text-warning-primary">
              {preview.ignored_columns.length > 0 && (
                <span>Not imported: {preview.ignored_columns.join(", ")}. New work items go to the Backlog.</span>
              )}
              {preview.too_many_rows && <span>Only the first {preview.max_rows.toLocaleString()} rows are read.</span>}
              {!preview.backlog && <span>This project has no Backlog state, so no new work items can be added.</span>}
            </div>
          )}

          <section className="overflow-hidden rounded-lg border border-subtle">
            <div className="flex flex-wrap items-center gap-1.5 border-b border-subtle px-3 py-2">
              {(["all", "create", "update", "error", "unchanged"] as TFilter[]).map((key) => {
                const count = key === "all" ? preview.rows.length : counts[key];
                if (key !== "all" && !count) return null;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setFilter(key)}
                    className={cn(
                      "rounded-md px-2.5 py-1 text-12 font-medium",
                      filter === key ? "bg-layer-2 text-primary" : "text-tertiary hover:text-primary"
                    )}
                  >
                    {key === "all" ? "All" : ACTIONS[key].label} <span className="tabular-nums">{count}</span>
                  </button>
                );
              })}
            </div>
            <div className="max-h-[52vh] overflow-auto">
              <table className="w-full min-w-[720px] border-collapse text-13">
                <thead className="sticky top-0 bg-layer-1">
                  <tr className="text-left text-11 font-semibold text-tertiary">
                    <th className="w-16 px-3 py-2">Row</th>
                    <th className="w-28 px-3 py-2">Action</th>
                    <th className="px-3 py-2">Work item</th>
                    <th className="px-3 py-2">Check</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.row} className="border-t border-subtle align-top">
                      <td className="px-3 py-2 text-12 text-tertiary tabular-nums">{row.row}</td>
                      <td className="px-3 py-2">
                        <span className={cn("rounded px-1.5 py-0.5 text-11 font-semibold", ACTIONS[row.action].tone)}>
                          {ACTIONS[row.action].label}
                        </span>
                      </td>
                      <td className="px-3 py-2">
                        <span className="text-primary">
                          {row.key && <span className="mr-1.5 text-12 text-tertiary">{row.key}</span>}
                          {row.title || <span className="text-placeholder">No title</span>}
                        </span>
                        {row.action === "update" && row.changes.length > 0 && (
                          <span className="block text-11 text-tertiary">Changes: {row.changes.join(", ")}</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-12">
                        {row.errors.length === 0 && row.warnings.length === 0 ? (
                          <span className="text-success-primary">Ready</span>
                        ) : (
                          <ul className="flex flex-col gap-1">
                            {row.errors.map((message) => (
                              <li key={message} className="text-danger-primary">
                                {message}
                              </li>
                            ))}
                            {row.warnings.map((message) => (
                              <li key={message} className="flex gap-1 text-warning-primary">
                                <AlertTriangle className="mt-0.5 h-3 w-3 flex-shrink-0" />
                                {message}
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                    </tr>
                  ))}
                  {!rows.length && (
                    <tr>
                      <td colSpan={4} className="px-3 py-8 text-center text-12 text-tertiary">
                        No rows.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <span className="flex-1 text-12 text-tertiary">
              {counts.error > 0
                ? `${counts.error} ${counts.error === 1 ? "row has" : "rows have"} a problem and will be left out. `
                : ""}
              Nothing is saved until you press Import.
            </span>
            <Link href={listPath}>
              <Button variant="secondary">Cancel</Button>
            </Link>
            <Button variant="primary" loading={importing} disabled={!toApply} onClick={() => void runImport()}>
              Import {toApply.toLocaleString()} {toApply === 1 ? "row" : "rows"}
            </Button>
          </div>
        </>
      )}
    </div>
  );
});

function Stat(props: { value: number; label: string; warn?: boolean }) {
  return (
    <span>
      <strong className={cn("block text-18 tabular-nums", props.warn ? "text-danger-primary" : "text-primary")}>
        {props.value.toLocaleString()}
      </strong>
      <span className="text-tertiary">{props.label}</span>
    </span>
  );
}
