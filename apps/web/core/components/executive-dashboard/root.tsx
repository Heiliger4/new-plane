import { observer } from "mobx-react";
import { usePathname, useSearchParams } from "next/navigation";
import useSWR from "swr";
import { ArrowLeft, CalendarClock, ChevronRight, LayoutDashboard, Lock, UserRound } from "lucide-react";
// plane imports
import { cn } from "@plane/utils";
// components
import {
  EXECUTIVE_DASHBOARD_PERMISSION,
  useFeaturePermissions,
} from "@/components/workspace-roles/use-feature-permissions";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { executiveDashboardService } from "@/services/executive-dashboard.service";
// local imports
import { LoadingBlock, STAT_FILTER_LABEL } from "./common";
import type { TDashboardStatFilter } from "./common";
import { DashboardPeople } from "./people";
import { DeadlineDashboard } from "@/components/deadlines/deadline-dashboard";
import { DashboardOnHoldPage, DashboardOverduePage } from "./follow-up";
import type { TAttentionTarget } from "./insights";
import { DashboardOverview, DashboardProjectsPage } from "./overview";
import type { TProjectDetailView } from "./project-detail";
import { DashboardProjectDetail } from "./project-detail";
import type { TSummarySection } from "./summary-cards";
import { DashboardTeamspaceDetail } from "./teamspaces";

type TSection = "overview" | "people" | "deadlines" | TSummarySection;
const SECTIONS = new Set<TSection>(["people", "deadlines", "projects", "overdue", "on-hold"]);
// the pages the summary cards open, under Overview in the breadcrumb
const CARD_PAGES: Record<TSummarySection, string> = {
  projects: "Projects",
  overdue: "Overdue work items",
  "on-hold": "Work on hold",
};

/**
 * Dashboard → Overview (headline, summary cards, attention, trend, projects, team load) → Project (sprints, modules,
 * teamspaces) → Teamspace workload, and Dashboard → People. The summary cards open the Projects, Overdue and On hold
 * pages. Where you are lives in the URL, so back/forward and shared links keep the context.
 */
export const ExecutiveDashboardRoot = observer(function ExecutiveDashboardRoot(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const router = useAppRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { isLoaded, hasPermission } = useFeaturePermissions(workspaceSlug);
  const allowed = hasPermission(EXECUTIVE_DASHBOARD_PERMISSION);

  const requested = searchParams.get("section") as TSection | null;
  const section: TSection = requested && SECTIONS.has(requested) ? requested : "overview";
  const projectId = searchParams.get("project");
  const projectView: TProjectDetailView = searchParams.get("view") === "modules" ? "modules" : "sprints";
  const selectedId = searchParams.get("item");
  const teamId = searchParams.get("team");
  const sprintId = searchParams.get("sprint");
  // the stat card to open the project page on (from "Needs your attention"), and the person to unfold on People
  const requestedShow = searchParams.get("show") as TDashboardStatFilter | null;
  const show = requestedShow && requestedShow in STAT_FILTER_LABEL ? requestedShow : null;
  const personId = searchParams.get("person");

  // project names for the breadcrumb (same request the overview makes, so it is cached)
  const { data: projects } = useSWR(allowed ? `DASHBOARD_PROJECTS_${workspaceSlug}` : null, () =>
    executiveDashboardService.getProjects(workspaceSlug)
  );
  const projectName = projects?.projects.find((project) => project.id === projectId)?.name;

  const navigate = (params: Record<string, string | null>, keep: string[] = []) => {
    const next = new URLSearchParams();
    for (const key of keep) {
      const value = searchParams.get(key);
      if (value) next.set(key, value);
    }
    for (const [key, value] of Object.entries(params)) if (value) next.set(key, value);
    const query = next.toString();
    router.push(query ? `${pathname}?${query}` : pathname);
  };

  /** An attention item opens what it is about: the work item itself when there is just one, else the list of them. */
  const openAttention = async (target: TAttentionTarget) => {
    if (target.type === "person") return navigate({ section: "people", person: target.memberId });
    if (target.type === "sprint")
      return navigate({ project: target.projectId, view: "sprints", item: target.sprintId });
    if (target.type === "items") {
      if (target.count === 1) {
        try {
          const found = await executiveDashboardService.getProjectItems(workspaceSlug, target.projectId, target.kind);
          const only = found.items.length === 1 ? found.items[0] : null;
          if (only) return router.push(`/${workspaceSlug}/browse/${only.identifier}/`);
        } catch {
          // couldn't look it up: the project's list of them below still gets there
        }
      }
      return navigate({ project: target.projectId, show: target.kind });
    }
    return navigate({ project: target.projectId });
  };

  if (!isLoaded)
    return (
      <div className="p-6">
        <LoadingBlock />
      </div>
    );
  if (!allowed)
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center">
        <Lock className="h-6 w-6 text-tertiary" />
        <p className="text-16 font-medium text-primary">You don&apos;t have access to the Dashboard</p>
        <p className="text-13 text-tertiary">Ask an admin to give your role &quot;View Executive Dashboard&quot;.</p>
      </div>
    );

  const crumbs: { label: string; onClick?: () => void }[] = [];
  if (section === "overview" && projectId) {
    crumbs.push({ label: "Overview", onClick: () => navigate({}) });
    crumbs.push({
      label: projectName ?? "Project",
      onClick: teamId ? () => navigate({ project: projectId }) : undefined,
    });
    if (teamId) crumbs.push({ label: "Teamspace workload" });
  }
  if (section !== "overview" && section !== "people" && section !== "deadlines") {
    crumbs.push({ label: "Overview", onClick: () => navigate({}) });
    crumbs.push({ label: CARD_PAGES[section] });
  }

  return (
    // block layout (not flex), so the header sections keep their natural height
    <div className="h-full w-full overflow-y-auto">
      <div className="mx-auto w-full max-w-[1600px] space-y-6 px-page-x py-6">
        {crumbs.length ? (
          <nav className="flex flex-wrap items-center gap-1.5 text-13" aria-label="Dashboard location">
            <button
              type="button"
              onClick={() => crumbs[crumbs.length - 2]?.onClick?.()}
              className="mr-1 grid h-7 w-7 place-items-center rounded-md border border-subtle text-secondary hover:bg-layer-1"
              aria-label="Back"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
            </button>
            {crumbs.map((crumb, index) => (
              <span key={crumb.label} className="flex items-center gap-1.5">
                {index > 0 && <ChevronRight className="h-3.5 w-3.5 text-tertiary" />}
                {crumb.onClick ? (
                  <button type="button" onClick={crumb.onClick} className="text-secondary hover:text-primary">
                    {crumb.label}
                  </button>
                ) : (
                  <span className="font-medium text-primary">{crumb.label}</span>
                )}
              </span>
            ))}
          </nav>
        ) : (
          <div className="flex w-fit items-center gap-1 rounded-lg border border-subtle bg-layer-1/50 p-1">
            {(
              [
                { key: "overview", label: "Overview", icon: LayoutDashboard },
                { key: "people", label: "People", icon: UserRound },
                { key: "deadlines", label: "Deadlines", icon: CalendarClock },
              ] as const
            ).map((tab) => (
              <button
                key={tab.key}
                type="button"
                onClick={() => navigate(tab.key === "overview" ? {} : { section: tab.key })}
                className={cn(
                  "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-13 font-medium transition-colors",
                  section === tab.key
                    ? "bg-surface-1 text-primary shadow-raised-100"
                    : "text-tertiary hover:text-secondary"
                )}
              >
                <tab.icon className="h-3.5 w-3.5" />
                {tab.label}
              </button>
            ))}
          </div>
        )}

        {section === "deadlines" && <DeadlineDashboard workspaceSlug={workspaceSlug} />}

        {section === "people" && (
          <DashboardPeople key={personId} workspaceSlug={workspaceSlug} openMemberId={personId} />
        )}

        {section === "overview" && !projectId && (
          <DashboardOverview
            workspaceSlug={workspaceSlug}
            onOpenProject={(id) => navigate({ project: id })}
            onOpenAttention={(target) => void openAttention(target)}
            onOpenSection={(next) => navigate({ section: next })}
          />
        )}

        {section === "projects" && (
          <DashboardProjectsPage workspaceSlug={workspaceSlug} onOpenProject={(id) => navigate({ project: id })} />
        )}

        {section === "overdue" && <DashboardOverduePage workspaceSlug={workspaceSlug} />}

        {section === "on-hold" && <DashboardOnHoldPage workspaceSlug={workspaceSlug} />}

        {section === "overview" && projectId && !teamId && (
          <DashboardProjectDetail
            key={`${projectId}-${show ?? ""}`}
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            initialFilter={show}
            view={projectView}
            selectedId={selectedId}
            onViewChange={(view) => navigate({ project: projectId, view })}
            onSelect={(id) => navigate({ project: projectId, view: projectView, item: id })}
            onOpenTeamspace={(id) => navigate({ project: projectId, team: id })}
          />
        )}

        {section === "overview" && projectId && teamId && (
          <DashboardTeamspaceDetail
            workspaceSlug={workspaceSlug}
            teamId={teamId}
            sprintId={sprintId}
            onSprintChange={(id) => navigate({ project: projectId, team: teamId, sprint: id })}
          />
        )}
      </div>
    </div>
  );
});
