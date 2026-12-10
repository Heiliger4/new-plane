import { observer } from "mobx-react";
import { ChevronsDownUp, ChevronsUpDown } from "lucide-react";
import type { TQaTab } from "@plane/types";
import { Outlet } from "react-router";
import { useEffect } from "react";
import { useParams, usePathname } from "next/navigation";
// components
import { ContentWrapper } from "@/components/core/content-wrapper";
import { PageHead } from "@/components/core/page-title";
import { QA_SHOWN_TABS, QaDisabledState, QaEmpty, QaTabs, qaTabOfPath } from "@/components/qa/common";
import { QA_TOOLBAR_SLOT_ID, useQaCompactHeader } from "@/components/qa/compact";
import { QaModuleProvider, QaModuleSwitcher } from "@/components/qa/module-context";
import { QaTrackerProvider, QaTrackerSwitcher, useQaTracker } from "@/components/qa/tracker-context";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useAppRouter } from "@/hooks/use-app-router";

/** Folds the header to one row (the page's toolbar joins the tab bar), or opens it again. */
function QaHeaderToggle() {
  const { compact, setCompact } = useQaCompactHeader();
  const Icon = compact ? ChevronsUpDown : ChevronsDownUp;
  return (
    <button
      type="button"
      onClick={() => setCompact(!compact)}
      className="grid h-7 w-7 place-items-center rounded-md text-tertiary hover:bg-layer-1 hover:text-primary"
      aria-label={compact ? "Expand the header" : "Collapse the header"}
      aria-pressed={compact}
      title={compact ? "Expand" : "Collapse"}
    >
      <Icon className="h-3.5 w-3.5" />
    </button>
  );
}

/** The module picker, for trackers with test cases (their cases and runs are per module). */
const QaTrackerModuleSwitcher = observer(function QaTrackerModuleSwitcher(props: {
  workspaceSlug: string;
  projectId: string;
}) {
  const { tracker } = useQaTracker();
  return tracker?.has_test_cases ? <QaModuleSwitcher {...props} /> : null;
});

/** The pages of the chosen tracker: a tracker without test cases only has its issues and their report. */
const QaTrackerPages = observer(function QaTrackerPages(props: { workspaceSlug: string; projectId: string }) {
  const { workspaceSlug, projectId } = props;
  const { tracker, isLoading } = useQaTracker();
  const pathname = usePathname();
  const router = useAppRouter();
  const issuesOnly = !!tracker && !tracker.has_test_cases;
  const onIssues = ["/qa/defects", "/qa/report", "/qa/intake", "/qa/inbox", "/qa/faq"].some((path) =>
    pathname.includes(path)
  );
  const tab = qaTabOfPath(pathname);
  const canView = (t: TQaTab) => tracker?.access?.[t]?.view !== false;
  // the first tab the person may view, for when they land on one they may not
  const firstTab = (
    [
      ["overview", ""],
      ["cases", "cases"],
      ["runs", "runs"],
      ["issues", "defects"],
      ["report", "report"],
      ["intake", "intake"],
    ] as const
  ).find(([t]) => (!issuesOnly || t === "issues" || t === "report" || t === "intake") && canView(t));
  const landed = tab === "overview" && !canView("overview");
  // only the shown pages open; any other goes to Defects (a help desk shows all of its pages)
  const hidden = !!tracker && !tracker.is_helpdesk && !QA_SHOWN_TABS.some((key) => pathname.includes(`/qa/${key}`));
  useEffect(() => {
    if (hidden) router.replace(`/${workspaceSlug}/projects/${projectId}/qa/defects`);
    else if (issuesOnly && !onIssues)
      router.replace(`/${workspaceSlug}/projects/${projectId}/qa/${tracker?.is_helpdesk ? "inbox" : "defects"}`);
    else if (landed && firstTab) router.replace(`/${workspaceSlug}/projects/${projectId}/qa/${firstTab[1]}`);
  }, [hidden, issuesOnly, onIssues, landed, firstTab, router, workspaceSlug, projectId, tracker?.is_helpdesk]);
  if (hidden || isLoading || !tracker || (issuesOnly && !onIssues) || (landed && firstTab)) return null;
  if (!canView(tab))
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="No access">Your teamspace can&apos;t see this in {tracker.name}.</QaEmpty>
      </div>
    );
  // a new tracker starts its pages afresh
  return (
    <div key={tracker.id} className="flex min-h-0 flex-1 flex-col overflow-y-auto">
      <Outlet />
    </div>
  );
});

function ProjectQaLayout() {
  const { workspaceSlug, projectId } = useParams();
  const { getProjectById } = useProject();
  const slug = workspaceSlug?.toString() ?? "";
  const id = projectId?.toString() ?? "";
  const project = getProjectById(id);

  return (
    <>
      <PageHead title={project?.name ? `${project.name} - Issue tracker` : undefined} />
      <ContentWrapper>
        {project && !project.qa_view ? (
          <QaDisabledState workspaceSlug={slug} projectId={id} />
        ) : (
          <QaTrackerProvider workspaceSlug={slug} projectId={id}>
            <QaModuleProvider workspaceSlug={slug} projectId={id}>
              <div className="flex h-full min-h-0 flex-col">
                <div className="flex flex-wrap items-center justify-between gap-x-4 border-b border-subtle pr-page-x">
                  <QaTabs workspaceSlug={slug} projectId={id} />
                  <div className="flex flex-wrap items-center gap-3">
                    {/* a page's toolbar moves here when the header is folded */}
                    <div id={QA_TOOLBAR_SLOT_ID} className="flex items-center gap-2 empty:hidden" />
                    <QaTrackerSwitcher workspaceSlug={slug} projectId={id} />
                    <QaTrackerModuleSwitcher workspaceSlug={slug} projectId={id} />
                    <QaHeaderToggle />
                  </div>
                </div>
                <QaTrackerPages workspaceSlug={slug} projectId={id} />
              </div>
            </QaModuleProvider>
          </QaTrackerProvider>
        )}
      </ContentWrapper>
    </>
  );
}

export default observer(ProjectQaLayout);
