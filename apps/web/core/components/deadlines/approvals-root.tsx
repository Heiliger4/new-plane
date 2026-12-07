import { useState } from "react";
import { observer } from "mobx-react";
import { usePathname, useSearchParams } from "next/navigation";
import { sortBy } from "lodash-es";
import useSWR from "swr";
import {
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  Download,
  FileSpreadsheet,
  Inbox,
  ListChecks,
  UserRound,
} from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { Logo } from "@plane/propel/emoji-icon-picker";
import { ChevronDownIcon, ProjectIcon } from "@plane/propel/icons";
import { CustomSearchSelect, Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
import { useProject } from "@/hooks/store/use-project";
// services
import type { TApprovalsTab, TDelayCase, TDelayCasePage } from "@/services/deadline.service";
import { deadlineService } from "@/services/deadline.service";
// local
import { DelayCaseModal } from "./case-view";
import { CaseStatusBadge } from "./status-badge";
import { ACTING_AS_LABEL, formatDate } from "./labels";
import { useApprovalsSummary } from "./use-approvals";

type TTab = TApprovalsTab;

function CaseRow(props: { delayCase: TDelayCase; tab: TTab; onOpen: () => void }) {
  const { delayCase, tab, onOpen } = props;
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 border-t border-subtle px-4 py-3 text-left first:border-t-0 hover:bg-layer-1"
    >
      {/* on a phone the title takes the whole row and who it waits for goes under it */}
      <span className="min-w-0 basis-full sm:flex-1 sm:basis-0">
        <span className="block truncate text-13 font-medium text-primary">
          {delayCase.issue_identifier} · {delayCase.issue_name}
        </span>
        <span className="block text-12 text-tertiary">
          {tab === "mine" ? "You" : delayCase.developer_name} missed {formatDate(delayCase.missed_date)} ·{" "}
          {delayCase.days_late} day{delayCase.days_late === 1 ? "" : "s"} late
          {tab === "waiting" && delayCase.acting_as
            ? ` · you decide as ${delayCase.acting_as_label ?? ACTING_AS_LABEL[delayCase.acting_as] ?? delayCase.acting_as}`
            : ""}
        </span>
      </span>
      {delayCase.is_past_due && (
        <span className="rounded-sm bg-danger-subtle px-1.5 py-0.5 text-10 font-medium text-danger-primary">
          Past its time limit
        </span>
      )}
      <CaseStatusBadge delayCase={delayCase} compact />
    </button>
  );
}

// cases per page in each tab
const CASES_PER_PAGE = 25;

/**
 * Approvals: one page for everyone, showing what waits on you for every role you hold (team lead, director, CTO,
 * admin), your own delays to justify, your past decisions and all cases (admins, directors, CTOs).
 */
export const ApprovalsRoot = observer(function ApprovalsRoot(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const router = useAppRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { data: summary, isLoading: summaryLoading } = useApprovalsSummary(workspaceSlug);
  // each filtered tab keeps its own choice: all cases start on the open ones, my delays on everything
  const [statusFilters, setStatusFilters] = useState<Record<string, string>>({
    all: "open",
    mine: "any",
    decided: "any",
  });
  // a range of missed due dates, per tab
  const [dateRanges, setDateRanges] = useState<Record<string, { from: string; to: string }>>({});
  // one project's cases, per tab ("" for every project)
  const [projectFilters, setProjectFilters] = useState<Record<string, string>>({});
  // the page shown, per tab and filters
  const [pages, setPages] = useState<Record<string, number>>({});
  const { workspaceProjectIds, getProjectById } = useProject();
  const projectOptions = sortBy(
    (workspaceProjectIds ?? []).flatMap((id) => {
      const project = getProjectById(id);
      return project && !project.archived_at
        ? [{ id: project.id, name: project.name, identifier: project.identifier, logo_props: project.logo_props }]
        : [];
    }),
    (project) => project.name.toLowerCase()
  );

  const tabs: { key: TTab; label: string; icon: typeof Inbox; count?: number; show: boolean }[] = [
    { key: "waiting", label: "Waiting on me", icon: Inbox, count: summary?.waiting_on_me, show: true },
    { key: "mine", label: "My delays", icon: UserRound, count: summary?.to_justify, show: true },
    { key: "decided", label: "Decided by me", icon: ClipboardCheck, show: !!summary?.is_approver },
    { key: "all", label: "All cases", icon: ListChecks, show: !!summary?.can_see_all },
  ];
  const visibleTabs = tabs.filter((tab) => tab.show);
  const requested = searchParams.get("tab") as TTab | null;
  const tab: TTab =
    requested && visibleTabs.some((item) => item.key === requested)
      ? requested
      : summary && summary.waiting_on_me === 0 && summary.to_justify > 0
        ? "mine"
        : "waiting";
  const caseId = searchParams.get("case");

  const setParams = (params: Record<string, string | null>) => {
    const next = new URLSearchParams(searchParams.toString());
    for (const [key, value] of Object.entries(params)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    const query = next.toString();
    router.push(query ? `${pathname}?${query}` : pathname);
  };

  const hasStatusFilter = tab === "all" || tab === "mine" || tab === "decided";
  const statusFilter = statusFilters[tab] ?? "any";
  const dateRange = dateRanges[tab] ?? { from: "", to: "" };
  const projectFilter = projectFilters[tab] ?? "";
  const selectedProject = projectOptions.find((project) => project.id === projectFilter);
  // the tab with its filters: each keeps its own page, so changing a filter starts again at page 1
  const filterKey = `${tab}_${projectFilter}_${hasStatusFilter ? `${statusFilter}_${dateRange.from}_${dateRange.to}` : ""}`;
  const page = pages[filterKey] ?? 1;
  const listKey = `APPROVALS_LIST_${workspaceSlug}_${filterKey}_${page}`;
  const {
    data: list,
    isLoading,
    mutate,
  } = useSWR(
    listKey,
    async (): Promise<TDelayCasePage> => {
      const filters: Record<string, string> = { page: String(page), per_page: String(CASES_PER_PAGE) };
      if (hasStatusFilter && statusFilter !== "any") filters.status = statusFilter;
      if (hasStatusFilter && dateRange.from) filters.from = dateRange.from;
      if (hasStatusFilter && dateRange.to) filters.to = dateRange.to;
      if (projectFilter) filters.project_id = projectFilter;
      return deadlineService.listCases(workspaceSlug, tab, filters);
    },
    { keepPreviousData: true }
  );

  if (!summaryLoading && summary && !summary.show) {
    return (
      <div className="mx-auto max-w-xl p-8 text-center">
        <CalendarClock className="mx-auto mb-2 size-8 text-tertiary" />
        <p className="text-14 font-medium text-primary">Nothing to approve</p>
        <p className="mt-1 text-13 text-tertiary">Delay justifications that wait on you will show here.</p>
      </div>
    );
  }

  const cases = list?.cases ?? [];

  return (
    <div className="flex h-full w-full flex-col gap-4 overflow-hidden p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-18 font-medium text-primary">Approvals</h2>
          <p className="text-13 text-tertiary">
            Missed deadlines: justifications go from the developer to the team lead, the director and the CTO.
          </p>
        </div>
        {summary?.can_see_all && (
          <div className="flex items-center gap-1.5">
            <a href={deadlineService.exportUrl(workspaceSlug, "xlsx")} target="_blank" rel="noreferrer">
              <Button variant="primary" size="sm" prependIcon={<FileSpreadsheet className="size-3.5" />}>
                Export to Excel
              </Button>
            </a>
            <a href={deadlineService.exportUrl(workspaceSlug, "csv")} target="_blank" rel="noreferrer">
              <Button variant="secondary" size="sm" prependIcon={<Download className="size-3.5" />}>
                CSV
              </Button>
            </a>
          </div>
        )}
      </div>
      <div className="flex w-full flex-wrap items-center gap-1 rounded-lg border border-subtle bg-layer-1/50 p-1 sm:w-fit">
        {visibleTabs.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setParams({ tab: item.key, case: null })}
            className={cn(
              "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-13 font-medium transition-colors",
              tab === item.key ? "bg-surface-1 text-primary shadow-raised-100" : "text-tertiary hover:text-secondary"
            )}
          >
            <item.icon className="size-3.5" />
            {item.label}
            {!!item.count && (
              <span className="rounded-full bg-danger-primary px-1.5 text-10 leading-4 font-semibold text-white">
                {item.count}
              </span>
            )}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {hasStatusFilter &&
          [
            { key: "any", label: "Everything" },
            { key: "open", label: "In progress" },
            { key: "approved", label: "Approved" },
            { key: "rejected", label: "Rejected" },
          ].map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => setStatusFilters({ ...statusFilters, [tab]: option.key })}
              className={cn("rounded-md border px-2 py-1 text-12", {
                "border-accent-strong bg-accent-subtle text-accent-primary": statusFilter === option.key,
                "border-subtle text-secondary hover:bg-layer-1": statusFilter !== option.key,
              })}
            >
              {option.label}
            </button>
          ))}
        {hasStatusFilter && <span className="mx-1 h-5 w-px bg-layer-3" />}
        <CustomSearchSelect
          value={projectFilter}
          onChange={(value: string) => setProjectFilters({ ...projectFilters, [tab]: value })}
          options={[
            {
              value: "",
              query: "All projects",
              content: <span className="text-secondary">All projects</span>,
            },
            ...projectOptions.map((project) => ({
              value: project.id,
              query: `${project.name} ${project.identifier}`,
              content: (
                <span className="flex min-w-0 items-center gap-2">
                  {project.logo_props ? (
                    <Logo logo={project.logo_props} size={14} />
                  ) : (
                    <ProjectIcon className="size-3.5" />
                  )}
                  <span className="truncate">{project.name}</span>
                </span>
              ),
            })),
          ]}
          maxHeight="md"
          optionsClassName="w-56"
          customButtonClassName="border-none p-0 bg-transparent hover:bg-transparent w-auto h-auto"
          customButton={
            <span
              aria-label="Project"
              className={cn(
                "flex max-w-48 items-center gap-1.5 rounded-md border px-2 py-1 text-12",
                selectedProject ? "border-accent-strong text-accent-primary" : "border-subtle text-primary"
              )}
            >
              {selectedProject?.logo_props ? (
                <Logo logo={selectedProject.logo_props} size={12} />
              ) : (
                <ProjectIcon className="size-3 flex-shrink-0" />
              )}
              <span className="truncate">{selectedProject?.name ?? "All projects"}</span>
              <ChevronDownIcon className="size-3 flex-shrink-0" aria-hidden="true" />
            </span>
          }
        />
        {hasStatusFilter && (
          <>
            <span className="mx-1 h-5 w-px bg-layer-3" />
            <span className="text-12 text-tertiary">Missed between</span>
            {(["from", "to"] as const).map((edge) => (
              <input
                key={edge}
                type="date"
                aria-label={edge === "from" ? "Missed from" : "Missed until"}
                value={dateRange[edge]}
                onChange={(event) =>
                  setDateRanges({ ...dateRanges, [tab]: { ...dateRange, [edge]: event.target.value } })
                }
                className="rounded-md border border-subtle bg-surface-1 px-2 py-1 text-12 text-primary"
              />
            ))}
            {(dateRange.from || dateRange.to) && (
              <button
                type="button"
                onClick={() => setDateRanges({ ...dateRanges, [tab]: { from: "", to: "" } })}
                className="text-12 text-accent-primary hover:underline"
              >
                Clear dates
              </button>
            )}
          </>
        )}
      </div>
      {/* only the list scrolls; the header, tabs, filters and pages stay put */}
      <div className="vertical-scrollbar scrollbar-sm min-h-0 overflow-y-auto rounded-xl border border-subtle bg-surface-1">
        {isLoading || !list ? (
          <Loader className="space-y-2 p-4">
            <Loader.Item height="44px" />
            <Loader.Item height="44px" />
          </Loader>
        ) : cases.length === 0 ? (
          <p className="px-4 py-8 text-center text-13 text-tertiary">
            {tab === "waiting"
              ? "Nothing waits on you."
              : tab === "mine" && statusFilter === "any" && !dateRange.from && !dateRange.to
                ? "You have no missed deadlines."
                : "No cases here."}
          </p>
        ) : (
          cases.map((delayCase) => (
            <CaseRow
              key={delayCase.id}
              delayCase={delayCase}
              tab={tab}
              onOpen={() => setParams({ case: delayCase.id })}
            />
          ))
        )}
      </div>
      {list && list.pages > 1 && (
        <nav className="flex flex-shrink-0 items-center justify-between text-12 text-tertiary" aria-label="Cases pages">
          <span>
            {(list.page - 1) * list.per_page + 1}–{Math.min(list.page * list.per_page, list.total)} of {list.total}{" "}
            cases
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              prependIcon={<ChevronLeft className="size-3.5" />}
              disabled={list.page <= 1}
              onClick={() => setPages({ ...pages, [filterKey]: list.page - 1 })}
            >
              Previous
            </Button>
            <span>
              Page {list.page} of {list.pages}
            </span>
            <Button
              variant="secondary"
              size="sm"
              appendIcon={<ChevronRight className="size-3.5" />}
              disabled={list.page >= list.pages}
              onClick={() => setPages({ ...pages, [filterKey]: list.page + 1 })}
            >
              Next
            </Button>
          </div>
        </nav>
      )}
      <DelayCaseModal
        workspaceSlug={workspaceSlug}
        caseId={caseId}
        categories={summary?.categories ?? []}
        onClose={() => {
          setParams({ case: null });
          void mutate();
        }}
      />
    </div>
  );
});
