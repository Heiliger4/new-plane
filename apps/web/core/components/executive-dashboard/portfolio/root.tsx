import { useState } from "react";
import type { ReactNode } from "react";
import useSWR from "swr";
import { Shapes } from "lucide-react";
// assets
import waveDark from "@/app/assets/dashboard/wave-dark.webp?url";
import waveLight from "@/app/assets/dashboard/wave-light.webp?url";
// plane imports
import { cn } from "@plane/utils";
// services
import { executiveDashboardService } from "@/services/executive-dashboard.service";
// local
import { EmptyBlock, ErrorBlock, LoadingBlock, errorMessage } from "../common";
import { Allocation, OnHold, OverdueAging, Teamspaces, Workforce } from "./breakdowns";
import { DeliveryRace, RemainingWork, WhereToFocus, WorkPipeline } from "./charts";
import { Highlights } from "./insights";
import { ManageWidgetsModal } from "./manage-widgets";
import { PortfolioHealth, SummaryCounters, SummaryHeadline } from "./summary";
import type { TPortfolioActions } from "./types";
import type { TPortfolioWidgetKey } from "./widgets";
import { PORTFOLIO_WIDGETS, usePortfolioWidgets } from "./widgets";
// oxlint-disable-next-line import/no-unassigned-import
import "./portfolio.css";

type Props = {
  workspaceSlug: string;
  /** the Overview / People tabs, drawn in the header as the design has them */
  tabs: { key: string; label: string; active: boolean; onClick: () => void }[];
  actions: TPortfolioActions;
};

/**
 * The dashboard's Overview, as designed: a headline over the wave, the counters, then the widgets, which each person
 * can reorder and switch on or off (Manage widgets).
 */
export function PortfolioDashboard(props: Props) {
  const { workspaceSlug, tabs, actions } = props;
  const [isManaging, setIsManaging] = useState(false);
  const widgets = usePortfolioWidgets(workspaceSlug);
  const { data, error, mutate } = useSWR(`DASHBOARD_OVERVIEW_${workspaceSlug}`, () =>
    executiveDashboardService.getOverview(workspaceSlug)
  );

  const render = (key: TPortfolioWidgetKey): ReactNode => {
    if (!data) return null;
    switch (key) {
      case "summary":
        return <SummaryCounters data={data} actions={actions} />;
      case "health":
        return <PortfolioHealth data={data} actions={actions} />;
      case "highlights":
        return <Highlights data={data} actions={actions} />;
      case "pipeline":
        return <WorkPipeline data={data} />;
      case "remaining":
        return <RemainingWork data={data} />;
      case "focus":
        return <WhereToFocus data={data} actions={actions} />;
      case "race":
        return <DeliveryRace data={data} />;
      case "aging":
        return <OverdueAging data={data} actions={actions} />;
      case "on_hold":
        return <OnHold data={data} actions={actions} />;
      case "teamspaces":
        return <Teamspaces data={data} actions={actions} />;
      case "workforce":
        return <Workforce data={data} actions={actions} />;
      case "allocation":
        return <Allocation data={data} actions={actions} />;
      default:
        return null;
    }
  };
  const spanOf = Object.fromEntries(PORTFOLIO_WIDGETS.map((widget) => [widget.key, widget.span]));
  const showSummary = widgets.visible.includes("summary");
  // the summary's counters sit in the header, so the grid starts with the next widget
  const gridKeys = widgets.visible.filter((key) => key !== "summary");

  return (
    <div className="pd min-h-full">
      {/* the header's background keeps to the content's width, as in the design, not the whole window */}
      <div className="pd-hero mx-auto mt-4 w-[calc(100%-2rem)] max-w-[1232px] rounded-[28px] sm:w-[calc(100%-4rem)]">
        <img src={waveLight} alt="" className="pd-hero-wave dark:hidden" />
        <img src={waveDark} alt="" className="pd-hero-wave hidden dark:block" />
        <div className="w-full px-4 pt-6 pb-8 sm:px-8">
          <div className="flex flex-wrap items-center gap-x-8 gap-y-3">
            <h1 className="text-24 font-semibold">Dashboard</h1>
            <nav className="flex items-center gap-1" aria-label="Dashboard sections">
              {tabs.map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  onClick={tab.onClick}
                  aria-current={tab.active ? "page" : undefined}
                  className={cn(
                    "rounded-full px-4 py-2 text-14 transition-colors",
                    tab.active ? "shadow-sm font-medium" : "pd-muted hover:opacity-80"
                  )}
                  style={
                    tab.active ? { background: "var(--pd-tab-active)", color: "var(--pd-tab-active-text)" } : undefined
                  }
                >
                  {tab.label}
                </button>
              ))}
            </nav>
            <button
              type="button"
              onClick={() => setIsManaging(true)}
              className="pd-card ml-auto flex items-center gap-1.5 rounded-full px-3 py-1.5 text-12 font-medium"
            >
              <Shapes className="size-3.5" /> Manage widgets
            </button>
          </div>

          {error ? (
            <div className="py-10">
              <ErrorBlock message={errorMessage(error)} onRetry={() => void mutate()} />
            </div>
          ) : !data ? (
            <div className="py-10">
              <LoadingBlock />
            </div>
          ) : data.projects.length === 0 ? (
            <div className="py-10">
              <EmptyBlock title="No projects to show" description="You aren't a member of any active project yet." />
            </div>
          ) : showSummary ? (
            <div className="space-y-6 pt-10">
              <SummaryHeadline data={data} actions={actions} />
              {render("summary")}
            </div>
          ) : null}
        </div>
      </div>

      {data && data.projects.length > 0 && (
        <div className="mx-auto w-full max-w-[1232px] px-4 pt-6 pb-12 sm:px-8">
          {gridKeys.length === 0 && !showSummary ? (
            <div className="pd-card p-10 text-center">
              <p className="text-15 font-medium">All the widgets are switched off</p>
              <button
                type="button"
                onClick={() => setIsManaging(true)}
                className="pd-link mt-2 text-14 hover:underline"
              >
                Manage widgets
              </button>
            </div>
          ) : (
            <div className="pd-grid">
              {gridKeys.map((key) => (
                <div key={key} className={`pd-span-${spanOf[key]} min-w-0`}>
                  {render(key)}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <ManageWidgetsModal
        isOpen={isManaging}
        onClose={() => setIsManaging(false)}
        settings={widgets.settings}
        onToggle={widgets.toggle}
        onMove={widgets.move}
        onReset={widgets.reset}
      />
    </div>
  );
}
