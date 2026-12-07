import { useRef, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSWRConfig } from "swr";
import { Download, FileSpreadsheet, Upload } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaImportPreview, TQaImportResult } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaSelect } from "./select";
import { QaEmpty } from "./common";
import { qaPath } from "./constants";
import { fileName, inputClass, qaErrorMessage, qaToastError, qaToastSuccess, saveBlob } from "./helpers";
import { useQaModule } from "./module-context";
import { useQaMembers, useQaPermissions } from "./use-qa";

type Props = { workspaceSlug: string; projectId: string };

const COLUMN_LABELS: Record<string, string> = {
  test_id: "Test ID → ID",
  title: "Title",
  description: "Description",
  category: "Category (or Priority)",
  automation: "Automation",
  precondition: "Precondition",
  steps: "Steps to Reproduce → Steps",
  smoke_set: "Smoke Set → smoke set",
  expected_result: "Expected Result",
  result: "Test Result → result in the run",
  remark: "Remark",
  assigned_qa: "Assigned QA",
  smoke_result: "Smoke Test Result → smoke set",
};

/** Project → QA → Test cases → Import from Excel: the one-time move of the workbook into eagleup. */
export const QaImport = observer(function QaImport(props: Props) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const { mutate: globalMutate } = useSWRConfig();
  const { isAdmin } = useQaPermissions(workspaceSlug, projectId);
  const { members } = useQaMembers(workspaceSlug, projectId);
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<TQaImportPreview>();
  const [error, setError] = useState<string>();
  const [reading, setReading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [done, setDone] = useState<TQaImportResult>();
  const [included, setIncluded] = useState<Record<string, boolean>>({});
  const [names, setNames] = useState<Record<string, string>>({});
  const [qaUsers, setQaUsers] = useState<Record<string, string>>({});
  const [mode, setMode] = useState<"run" | "cases">("run");
  const [runName, setRunName] = useState("");
  // a workbook is one module: one of the project's modules (the Modules tab)
  const { modules, setModuleId, refreshModules } = useQaModule();
  const [targetModuleId, setTargetModuleId] = useState("");
  // the template comes first: upload opens once it is downloaded, or the QA says they already have one
  const [hasTemplate, setHasTemplate] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const downloadTemplate = async () => {
    setDownloading(true);
    try {
      saveBlob(await qaService.downloadTemplate(workspaceSlug, projectId), fileName("Test cases template"));
      setHasTemplate(true);
    } catch (e) {
      qaToastError(e, "Template not downloaded");
    } finally {
      setDownloading(false);
    }
  };

  if (!isAdmin)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="Only project admins can import test cases" />
      </div>
    );

  const choose = async (picked: File | undefined) => {
    if (!picked) return;
    setFile(picked);
    setPreview(undefined);
    setDone(undefined);
    setError(undefined);
    setReading(true);
    try {
      const result = await qaService.previewImport(workspaceSlug, projectId, picked);
      setPreview(result);
      setIncluded(Object.fromEntries(result.services.map((s) => [s.tab, true])));
      setNames(Object.fromEntries(result.services.map((s) => [s.tab, s.name])));
      setQaUsers({});
    } catch (e) {
      setError(qaErrorMessage(e, "The file could not be read."));
    } finally {
      setReading(false);
    }
  };

  const tabs = preview?.services.filter((s) => included[s.tab]) ?? [];
  const caseCount = tabs.reduce((n, s) => n + s.cases, 0);
  const runNameMissing = mode === "run" && !runName.trim();
  const targetModule = modules?.find((m) => m.id === targetModuleId);
  const moduleMissing = !targetModule;

  const runImport = async () => {
    if (!file || !preview || !tabs.length || runNameMissing) return;
    setImporting(true);
    setError(undefined);
    try {
      const result = await qaService.runImport(workspaceSlug, projectId, file, {
        tabs: tabs.map((s) => s.tab),
        names,
        qa_users: Object.fromEntries(Object.entries(qaUsers).filter(([, id]) => !!id)),
        run_name: mode === "run" ? runName.trim() : "",
        module_id: targetModuleId,
      });
      setDone(result);
      await refreshModules();
      setModuleId(result.module_id);
      qaToastSuccess("Import finished", `${result.cases_created + result.cases_updated} test cases imported.`);
      void globalMutate((key) => typeof key === "string" && key.startsWith("QA_"));
    } catch (e) {
      setError(qaErrorMessage(e, "The import did not finish. Nothing was saved."));
    } finally {
      setImporting(false);
    }
  };

  const step = done ? 4 : preview ? 3 : hasTemplate ? 2 : 1;

  return (
    <div className="mx-auto flex w-full max-w-[1160px] flex-col gap-4 px-page-x py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-13 text-secondary">
          <Link className="hover:underline" href={qaPath(workspaceSlug, projectId, "cases")}>
            Test cases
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

      <input
        ref={inputRef}
        type="file"
        accept=".xlsx,.xlsm,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        className="hidden"
        onChange={(e) => {
          void choose(e.target.files?.[0]);
          e.target.value = "";
        }}
      />

      {!preview && (
        <section
          className="flex flex-wrap items-center gap-4 rounded-lg border border-subtle p-4"
          aria-label="Template"
        >
          <FileSpreadsheet className="h-9 w-9 flex-shrink-0 text-success-primary" />
          <div className="min-w-[240px] flex-1">
            <div className="text-14 font-semibold text-primary">1. Start from the template</div>
            <p className="text-12 text-secondary">
              Download the Excel template and write your test cases in it: one tab per service, the header in row 10 and
              the cases from row 11, with lists for Category, Automation and Test Result. The Sample tab shows how.
            </p>
            <label className="mt-2 flex items-center gap-2 text-12 text-secondary">
              <input type="checkbox" checked={hasTemplate} onChange={(e) => setHasTemplate(e.target.checked)} />I
              already have a workbook in this format
            </label>
          </div>
          <Button
            variant={hasTemplate ? "secondary" : "primary"}
            loading={downloading}
            prependIcon={<Download className="h-3.5 w-3.5" />}
            onClick={() => void downloadTemplate()}
          >
            Download template
          </Button>
        </section>
      )}

      {!preview && (
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={reading || !hasTemplate}
          title={hasTemplate ? undefined : "Download the template first"}
          className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-subtle p-10 text-center hover:bg-layer-transparent-hover disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-transparent"
        >
          <Upload className="h-8 w-8 text-tertiary" />
          <span className="text-14 font-medium text-primary">
            {reading ? "Reading the workbook…" : "2. Upload the filled-in workbook (.xlsx)"}
          </span>
          <span className="max-w-md text-12 text-secondary">
            {hasTemplate
              ? "You check what was found before anything is saved."
              : "Download the template first, or tick that you already have a workbook in this format."}
          </span>
        </button>
      )}

      {error && (
        <div className="rounded-md border border-danger-subtle bg-danger-subtle px-3 py-2 text-13 text-danger-primary">
          {error}
        </div>
      )}

      {done && (
        <div className="flex flex-col gap-2 rounded-lg border border-success-subtle bg-success-subtle p-4 text-13">
          <strong className="text-success-primary">Import finished</strong>
          <span className="text-primary">
            {done.services_created} services created, {done.services_updated} updated · {done.cases_created} cases
            created, {done.cases_updated} updated
            {done.run_id ? ` · ${done.results} results in ${runName}` : ""}.
          </span>
          <div>
            <Button variant="primary" onClick={() => router.push(qaPath(workspaceSlug, projectId, "cases"))}>
              Go to Test cases
            </Button>
          </div>
        </div>
      )}

      {preview && !done && (
        <>
          <div className="flex flex-wrap items-center gap-4 rounded-lg border border-subtle p-4">
            <FileSpreadsheet className="h-9 w-9 text-success-primary" />
            <div className="min-w-[200px] flex-1">
              <div className="text-14 font-semibold text-primary">{file?.name}</div>
              <div className="text-12 text-tertiary">
                {preview.services.length + preview.skipped_tabs.length} tabs read
              </div>
            </div>
            <div className="flex flex-wrap gap-5 text-12">
              <Stat value={preview.totals.services} label="services" />
              <Stat value={preview.totals.cases.toLocaleString()} label="test cases" />
              <Stat value={preview.totals.with_result.toLocaleString()} label="with a result" />
              <Stat value={preview.totals.warnings} label="to check" warn={preview.totals.warnings > 0} />
            </div>
            <Button variant="secondary" onClick={() => inputRef.current?.click()}>
              Choose another file
            </Button>
          </div>

          <div className="flex flex-wrap items-start gap-4">
            <section className="min-w-0 flex-[999_1_560px] overflow-x-auto rounded-lg border border-subtle">
              <div className="flex items-center justify-between border-b border-subtle px-4 py-3">
                <strong className="text-13 font-semibold text-primary">Tabs → services</strong>
                <span className="text-12 text-tertiary">Rename here if you like</span>
              </div>
              <table className="w-full min-w-[620px] border-collapse text-13">
                <thead>
                  <tr className="bg-layer-1 text-left text-11 font-semibold text-tertiary">
                    <th className="px-3 py-2">
                      <input
                        type="checkbox"
                        aria-label="Import all tabs"
                        checked={preview.services.every((s) => included[s.tab])}
                        onChange={(e) =>
                          setIncluded(Object.fromEntries(preview.services.map((s) => [s.tab, e.target.checked])))
                        }
                      />
                    </th>
                    <th className="px-3 py-2">Tab</th>
                    <th className="px-3 py-2">Service name</th>
                    <th className="px-3 py-2 text-right">Cases</th>
                    <th className="px-3 py-2 text-right">With result</th>
                    <th className="px-3 py-2">Check</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.services.map((s) => (
                    <tr key={s.tab} className="border-t border-subtle align-top">
                      <td className="px-3 py-2">
                        <input
                          type="checkbox"
                          aria-label={`Import ${s.tab}`}
                          checked={!!included[s.tab]}
                          onChange={(e) => setIncluded((c) => ({ ...c, [s.tab]: e.target.checked }))}
                        />
                      </td>
                      <td className="font-mono px-3 py-2 text-12 text-secondary">{s.tab}</td>
                      <td className="px-3 py-2">
                        <input
                          className={cn(inputClass, "w-48 py-1")}
                          value={names[s.tab] ?? s.name}
                          aria-label={`Service name for ${s.tab}`}
                          onChange={(e) => setNames((n) => ({ ...n, [s.tab]: e.target.value }))}
                        />
                      </td>
                      <td className="px-3 py-2 text-right">{s.cases}</td>
                      <td className="px-3 py-2 text-right">{s.with_result}</td>
                      <td className="px-3 py-2 text-12">
                        {s.warnings.length ? (
                          <ul className="flex flex-col gap-1 text-warning-primary">
                            {s.warnings.map((w) => (
                              <li key={w}>{w}</li>
                            ))}
                          </ul>
                        ) : (
                          <span className="text-success-primary">Ready</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>

            <div className="flex min-w-0 flex-[1_1_320px] flex-col gap-4">
              <section className="flex flex-col gap-1.5 rounded-lg border border-subtle p-4 text-12">
                <strong className="text-13 font-semibold text-primary">Columns matched</strong>
                {Array.from(new Set(preview.services.flatMap((s) => s.columns))).map((column) => (
                  <div key={column} className="flex justify-between gap-2">
                    <span className="text-secondary">{COLUMN_LABELS[column] ?? column}</span>
                    <span className="text-success-primary">✓</span>
                  </div>
                ))}
              </section>
              <section className="flex flex-col gap-1.5 rounded-lg border border-subtle p-4">
                <strong className="text-13 font-semibold text-primary">Tabs not imported</strong>
                <p className="text-12 text-secondary">
                  {preview.skipped_tabs.join(", ") || "None"}. The trackers and the Test Report are worked out by
                  eagleup from the results.
                </p>
              </section>
              {preview.qa_names.length > 0 && (
                <section className="flex flex-col gap-2 rounded-lg border border-subtle p-4">
                  <strong className="text-13 font-semibold text-primary">Assigned QA names</strong>
                  {preview.qa_names.map((qa) => (
                    <div key={qa.name} className="flex flex-wrap items-center gap-2 text-13">
                      <span className="flex-1 text-primary">
                        {qa.name} <span className="text-12 text-tertiary">· {qa.cases.toLocaleString()} cases</span>
                      </span>
                      <span className="text-tertiary">→</span>
                      <QaSelect
                        variant="inline"
                        ariaLabel={`eagleup member for ${qa.name}`}
                        value={qaUsers[qa.name] ?? ""}
                        placeholder="Choose a member…"
                        onChange={(value) => setQaUsers((u) => ({ ...u, [qa.name]: value }))}
                        options={members.map((m) => ({ value: m.id, label: m.name }))}
                      />
                    </div>
                  ))}
                </section>
              )}
            </div>
          </div>

          <section className="flex flex-col gap-2.5 rounded-lg border border-subtle p-4" aria-label="Module">
            <strong className="text-13 font-semibold text-primary">Import into which module</strong>
            <p className="text-12 text-secondary">
              One workbook is one module, like BPS or CPS. Its tabs become the module&apos;s services. Modules are the
              project&apos;s own, made in the Modules tab.
            </p>
            {modules?.length ? (
              <div className="flex flex-wrap items-center gap-3 text-13">
                <QaSelect
                  variant="inline"
                  ariaLabel="Module"
                  placeholder="Choose a module…"
                  value={targetModuleId}
                  onChange={setTargetModuleId}
                  options={modules.map((m) => ({
                    value: m.id,
                    label: m.name,
                    hint: m.case_count
                      ? `${m.case_count.toLocaleString()} cases: they are updated`
                      : "No test cases yet",
                  }))}
                />
                {targetModule && targetModule.case_count > 0 && (
                  <span className="text-12 text-warning-primary">
                    {targetModule.name} already has {targetModule.case_count.toLocaleString()} cases: matching Test IDs
                    are updated, new ones added.
                  </span>
                )}
              </div>
            ) : (
              <Link
                className="text-13 text-accent-primary hover:underline"
                href={`/${workspaceSlug}/projects/${projectId}/modules`}
              >
                This project has no modules yet: create one in Modules →
              </Link>
            )}
          </section>

          <section className="flex flex-col gap-2.5 rounded-lg border border-subtle p-4">
            <strong className="text-13 font-semibold text-primary">
              What to do with the results already in the file
            </strong>
            <div className="flex flex-wrap gap-2.5">
              {[
                {
                  value: "run" as const,
                  label: "Bring them in as a test run",
                  description: "Creates a run with every result as it is in the file.",
                },
                {
                  value: "cases" as const,
                  label: "Import the cases only",
                  description: "Results stay empty; start a new run when testing begins.",
                },
              ].map((option) => (
                <label
                  key={option.value}
                  aria-label={option.label}
                  className={cn(
                    "flex flex-[1_1_280px] cursor-pointer gap-2.5 rounded-md border px-3 py-2.5 text-13",
                    mode === option.value ? "border-accent-strong bg-accent-subtle" : "border-subtle"
                  )}
                >
                  <input
                    type="radio"
                    name="qa-import-mode"
                    checked={mode === option.value}
                    onChange={() => setMode(option.value)}
                    className="mt-0.5"
                  />
                  <span>
                    <span className="block font-medium text-primary">{option.label}</span>
                    <span className="text-12 text-tertiary">{option.description}</span>
                  </span>
                </label>
              ))}
            </div>
            {mode === "run" && (
              <input
                className={cn(inputClass, "max-w-xs")}
                value={runName}
                onChange={(e) => setRunName(e.target.value)}
                placeholder="Run name, e.g. Regression 6"
                aria-label="Run name"
              />
            )}
          </section>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <span className="flex-1 text-12 text-tertiary">
              Nothing is saved until you press Import. Importing again updates cases matched by service and Test ID; it
              does not duplicate them.
            </span>
            <Link href={qaPath(workspaceSlug, projectId, "cases")}>
              <Button variant="secondary">Cancel</Button>
            </Link>
            <Button
              variant="primary"
              loading={importing}
              disabled={!tabs.length || runNameMissing || moduleMissing}
              onClick={() => void runImport()}
            >
              Import {caseCount.toLocaleString()} test cases
            </Button>
          </div>
        </>
      )}
    </div>
  );
});

function Stat(props: { value: string | number; label: string; warn?: boolean }) {
  return (
    <span>
      <strong className={cn("block text-18", props.warn ? "text-warning-primary" : "text-primary")}>
        {props.value}
      </strong>
      <span className="text-tertiary">{props.label}</span>
    </span>
  );
}
