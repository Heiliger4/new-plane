import { observer } from "mobx-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ClipboardCheck } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaCounts, TQaResult, TQaTab, TQaTestRun } from "@plane/types";
import { cn } from "@plane/utils";
// components
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import { QaSelect } from "./select";
import { QA_RUN_STATUS, QA_SERIES, qaPath } from "./constants";
import { resultClass, useQaResultValues } from "./result-values";
import { useQaTracker } from "./tracker-context";
import { useQaPermissions } from "./use-qa";

export function QaResultPill(props: { result: TQaResult; className?: string }) {
  const { byKey } = useQaResultValues();
  const meta = byKey[props.result];
  return (
    <span
      className={cn(
        "inline-flex items-center rounded px-1.5 py-0.5 text-11 font-semibold whitespace-nowrap",
        resultClass(meta),
        props.className
      )}
      title={meta?.description}
    >
      {meta?.label ?? props.result.replaceAll("_", " ")}
    </span>
  );
}

export function QaRunStatusBadge(props: { status: TQaTestRun["status"] }) {
  const meta = QA_RUN_STATUS[props.status];
  return <span className={cn("rounded-full px-2 py-0.5 text-11 font-semibold", meta.className)}>{meta.label}</span>;
}

/**
 * Passed, failed and blocked out of all cases, on an empty track (the rest: not run, deferred, N/A).
 * Segments sit 2px apart with rounded ends; each one names itself on hover.
 */
export function QaResultBar(props: { counts: TQaCounts | null | undefined; className?: string }) {
  const { counts } = props;
  const total = Math.max(counts?.total ?? 0, 1);
  return (
    <div
      className={cn("flex h-2 w-full gap-0.5 overflow-hidden rounded bg-layer-1", props.className)}
      role="img"
      aria-label={
        counts
          ? `${counts.passed} passed, ${counts.failed} failed, ${counts.blocked} blocked, ${counts.not_run} not run`
          : "No results"
      }
    >
      {counts &&
        QA_SERIES.map((series) =>
          counts[series.key] ? (
            <span
              key={series.key}
              title={`${series.label}: ${counts[series.key].toLocaleString()}`}
              className={cn("h-full rounded first:rounded-l last:rounded-r", series.className)}
              style={{ width: `${(counts[series.key] / total) * 100}%` }}
            />
          ) : null
        )}
    </div>
  );
}

/** The legend of the result bars: the three series and the empty track. */
export function QaResultLegend(props: { counts?: TQaCounts | null }) {
  const { counts } = props;
  return (
    <div className="flex flex-wrap gap-4 text-12 text-secondary">
      {QA_SERIES.map((series) => (
        <span key={series.key} className="flex items-center gap-1.5">
          <span className={cn("h-2.5 w-2.5 rounded-sm", series.className)} />
          {series.label}
          {counts && <span className="text-tertiary">{counts[series.key].toLocaleString()}</span>}
        </span>
      ))}
      <span className="flex items-center gap-1.5">
        <span className="h-2.5 w-2.5 rounded-sm border border-subtle bg-layer-1" />
        Not run, deferred or N/A
        {counts && (
          <span className="text-tertiary">
            {(counts.not_run + counts.deferred + counts.not_applicable).toLocaleString()}
          </span>
        )}
      </span>
    </div>
  );
}

export function QaStatTile(props: { label: string; value: string | number; hint?: string; tone?: string }) {
  return (
    <div className="flex min-w-[120px] flex-1 flex-col gap-0.5 rounded-lg border border-subtle px-3 py-2.5">
      <span className="text-12 text-tertiary">{props.label}</span>
      <span className={cn("text-20 font-semibold text-primary", props.tone)}>{props.value}</span>
      {props.hint && <span className="text-11 text-tertiary">{props.hint}</span>}
    </div>
  );
}

const n = (v: number | undefined) => (v ?? 0).toLocaleString();

export function QaCountTiles(props: { counts: TQaCounts | null | undefined; compact?: boolean }) {
  const c = props.counts;
  // the folded header: the same numbers on one slim line
  if (props.compact)
    return (
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-md border border-subtle px-3 py-1.5 text-12 text-secondary">
        <span>
          <span className="font-semibold text-primary">{n(c?.total)}</span> cases
        </span>
        <span>
          <span className="font-semibold text-primary">{n(c?.executed)}</span> executed ({c?.executed_pct ?? 0}%)
        </span>
        <span>
          <span className="font-semibold text-success-primary">{n(c?.passed)}</span> passed ({c?.pass_rate ?? 0}%)
        </span>
        <span>
          <span className="font-semibold text-danger-primary">{n(c?.failed)}</span> failed
        </span>
        <span>
          <span className="font-semibold text-warning-primary">{n(c?.blocked)}</span> blocked
        </span>
        <span>
          <span className="font-semibold text-primary">{n(c?.not_run)}</span> not run
        </span>
      </div>
    );
  return (
    <div className="flex flex-wrap gap-3">
      <QaStatTile label="Test cases" value={n(c?.total)} />
      <QaStatTile label="Executed" value={n(c?.executed)} hint={`${c?.executed_pct ?? 0}% of all cases`} />
      <QaStatTile
        label="Passed"
        value={n(c?.passed)}
        hint={`${c?.pass_rate ?? 0}% pass rate`}
        tone="text-success-primary"
      />
      <QaStatTile label="Failed" value={n(c?.failed)} tone="text-danger-primary" />
      <QaStatTile label="Blocked" value={n(c?.blocked)} tone="text-warning-primary" />
      <QaStatTile label="Not run" value={n(c?.not_run)} />
    </div>
  );
}

const TABS: { key: string; label: string; tab: TQaTab }[] = [
  { key: "", label: "Overview", tab: "overview" },
  { key: "cases", label: "Test cases", tab: "cases" },
  { key: "runs", label: "Test runs", tab: "runs" },
  { key: "defects", label: "Defects", tab: "issues" },
  { key: "report", label: "Report", tab: "report" },
  { key: "intake", label: "Intake", tab: "intake" },
];

/** The Issue tracker pages shown for now (the tab keys); the others come later. A help desk shows all of its own. */
export const QA_SHOWN_TABS = ["defects"];

/** Whether a tracker shows the page with this tab key. */
export const isQaTabShown = (tracker: { is_helpdesk?: boolean } | undefined, key: string) =>
  !!tracker?.is_helpdesk || QA_SHOWN_TABS.includes(key);

/** The tab a QA page belongs to, from its path. */
export const qaTabOfPath = (pathname: string): TQaTab => {
  const part = pathname.split("/qa")[1]?.split("/")[1] ?? "";
  if (part === "cases" || part === "import") return "cases";
  if (part === "runs") return "runs";
  if (part === "defects" || part === "inbox" || part === "faq") return "issues";
  if (part === "report") return "report";
  if (part === "intake") return "intake";
  return "overview";
};

export function QaTabs(props: { workspaceSlug: string; projectId: string }) {
  const { workspaceSlug, projectId } = props;
  const pathname = usePathname().replace(/\/$/, "");
  const base = qaPath(workspaceSlug, projectId);
  const { tracker } = useQaTracker();
  // a tracker without test cases only has its issues and their report; tabs the person may not view are hidden
  const tabs = (
    tracker?.has_test_cases
      ? TABS
      : tracker?.is_helpdesk
        ? [
            { key: "inbox", label: "Inbox", tab: "issues" as const },
            { key: "defects", label: "Tickets", tab: "issues" as const },
            { key: "faq", label: "FAQ", tab: "issues" as const },
            { key: "report", label: "Report", tab: "report" as const },
            { key: "intake", label: "Intake", tab: "intake" as const },
          ]
        : [
            { key: "defects", label: "Issues", tab: "issues" as const },
            { key: "report", label: "Report", tab: "report" as const },
            { key: "intake", label: "Intake", tab: "intake" as const },
          ]
  )
    .filter((t) => isQaTabShown(tracker, t.key))
    .filter((t) => tracker?.access?.[t.tab]?.view !== false);
  return (
    <nav className="-mb-px flex gap-1 px-page-x" aria-label="Issue tracker">
      {tabs.map((tab) => {
        const href = tab.key ? `${base}/${tab.key}` : base;
        const active = tab.key ? pathname.startsWith(href) : pathname === base;
        return (
          <Link
            key={tab.key || "overview"}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "-mb-px border-b-2 px-3 py-2.5 text-13 font-medium",
              active ? "border-accent-primary text-primary" : "border-transparent text-secondary hover:text-primary"
            )}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}

export const QaDisabledState = observer(function QaDisabledState(props: { workspaceSlug: string; projectId: string }) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const { isAdmin } = useQaPermissions(workspaceSlug, projectId);
  return (
    <div className="flex h-full w-full flex-col items-center justify-center gap-3 p-6 text-center">
      <ClipboardCheck className="h-10 w-10 text-tertiary" />
      <h3 className="text-16 font-medium text-primary">The issue tracker is turned off for this project</h3>
      <p className="max-w-md text-13 text-secondary">
        Turn it on in the project features to track QA, security and other issues here.
      </p>
      <Button
        variant="primary"
        disabled={!isAdmin}
        onClick={() => router.push(`/${workspaceSlug}/settings/projects/${projectId}/features/qa`)}
      >
        Go to project features
      </Button>
    </div>
  );
});

/** A run picker: "Recording results in [Regression 6 · Active]". */
export function QaRunPicker(props: {
  runs: TQaTestRun[] | undefined;
  value: string | undefined;
  onChange: (runId: string) => void;
  label?: string;
}) {
  const { runs, value, onChange, label = "Test run" } = props;
  if (!runs?.length) return null;
  return (
    <div className="flex items-center gap-2 text-13 text-secondary">
      {label && <span>{label}</span>}
      <QaSelect
        variant="inline"
        ariaLabel={label}
        value={value ?? ""}
        onChange={onChange}
        options={runs.map((run) => ({ value: run.id, label: run.name }))}
      />
    </div>
  );
}

export function QaEmpty(props: { title: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-subtle p-10 text-center">
      <span className="text-14 font-medium text-primary">{props.title}</span>
      {props.children && <div className="max-w-md text-13 text-secondary">{props.children}</div>}
    </div>
  );
}
