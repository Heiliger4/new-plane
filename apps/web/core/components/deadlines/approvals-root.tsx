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
  Briefcase,
  CircleDot,
  ListChecks,
  Timer,
  UserRound,
} from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { Loader } from "@plane/ui";
import { cn, getDate, renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateRangeDropdown } from "@/components/dropdowns/date-range";
import { QaAppliedFilters, QaFilterMenu } from "@/components/qa/filter-menu";
import type { TQaFilterGroup, TQaFilterValue } from "@/components/qa/filter-menu";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
import { useMember } from "@/hooks/store/use-member";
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

// the steps a case can wait at, and how it can end
const STEP_OPTIONS = [
  { value: "open", label: "In progress" },
  { value: "awaiting_justification", label: "Waiting for the justification" },
  { value: "pending_lead", label: "With the team lead" },
  { value: "pending_director", label: "With the director" },
  { value: "pending_cto", label: "With the CTO" },
  { value: "pending_admin", label: "With an admin" },
];
const DECIDED_OPTIONS = [
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
  { value: "cancelled", label: "Cancelled" },
];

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
  // each tab keeps its own filters: all cases start on the open ones
  const [filtersByTab, setFiltersByTab] = useState<Record<string, TQaFilterValue>>({ all: { status: ["open"] } });
  // a range of missed due dates, per tab
  const [dateRanges, setDateRanges] = useState<Record<string, { from: string; to: string }>>({});
  const {
    getUserDetails,
    workspace: { workspaceMemberIds },
  } = useMember();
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
    { key: "mine", label: "My delays", icon: UserRound, count: summary?.my_open ?? summary?.to_justify, show: true },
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

  const filters = filtersByTab[tab] ?? {};
  const setFilters = (next: TQaFilterValue) => setFiltersByTab({ ...filtersByTab, [tab]: next });
  const dateRange = dateRanges[tab] ?? { from: "", to: "" };
  const filtered = Object.values(filters).some((values) => values.length) || !!dateRange.from || !!dateRange.to;
  // what waits on you is always still open: its filters are the steps only
  const statusOptions = tab === "waiting" ? STEP_OPTIONS : [...STEP_OPTIONS, ...DECIDED_OPTIONS];
  const filterGroups: TQaFilterGroup[] = [
    {
      key: "project",
      label: "Project",
      icon: Briefcase,
      options: projectOptions.map((project) => ({ value: project.id, label: project.name })),
    },
    { key: "status", label: "Step", icon: CircleDot, options: statusOptions },
    ...(tab === "mine"
      ? []
      : [
          {
            key: "developer",
            label: "Developer",
            icon: UserRound,
            options: sortBy(
              (workspaceMemberIds ?? []).flatMap((id) => {
                const person = getUserDetails(id);
                return person && !person.is_bot ? [{ value: id, label: person.display_name }] : [];
              }),
              (option) => option.label.toLowerCase()
            ),
          },
        ]),
    {
      key: "time_limit",
      label: "Time limit",
      icon: Timer,
      options: [
        { value: "past", label: "Past its time limit" },
        { value: "within", label: "Within its time limit" },
      ],
    },
  ];
  // the tab with its filters: each keeps its own page, so changing a filter starts again at page 1
  const filterKey = `${tab}_${JSON.stringify(filters)}_${dateRange.from}_${dateRange.to}`;
  const page = pages[filterKey] ?? 1;
  const listKey = `APPROVALS_LIST_${workspaceSlug}_${filterKey}_${page}`;
  const {
    data: list,
    isLoading,
    mutate,
  } = useSWR(
    listKey,
    async (): Promise<TDelayCasePage> => {
      const query: Record<string, string> = { page: String(page), per_page: String(CASES_PER_PAGE) };
      const param = { project: "project_id", status: "status", developer: "developer_id", time_limit: "time_limit" };
      for (const [key, name] of Object.entries(param)) {
        if (filters[key]?.length) query[name] = filters[key].join(",");
      }
      if (dateRange.from) query.from = dateRange.from;
      if (dateRange.to) query.to = dateRange.to;
      return deadlineService.listCases(workspaceSlug, tab, query);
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
      {/* the tabs on the left, the filters in the right corner; the chosen filters under them */}
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex w-full flex-wrap items-center gap-1 rounded-lg border border-subtle bg-layer-1/50 p-1 sm:w-fit">
            {visibleTabs.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setParams({ tab: item.key, case: null })}
                className={cn(
                  "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-13 font-medium transition-colors",
                  tab === item.key
                    ? "bg-surface-1 text-primary shadow-raised-100"
                    : "text-tertiary hover:text-secondary"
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
          <div className="flex flex-wrap items-center gap-1.5 sm:ml-auto">
            <QaFilterMenu groups={filterGroups} value={filters} onChange={setFilters} />
            <span className="mx-1 h-5 w-px bg-layer-3" />
            <span className="text-12 text-tertiary">Missed between</span>
            <DateRangeDropdown
              buttonVariant="border-with-text"
              className="h-7"
              value={{ from: getDate(dateRange.from), to: getDate(dateRange.to) }}
              onSelect={(next) =>
                setDateRanges({
                  ...dateRanges,
                  [tab]: {
                    from: next?.from ? (renderFormattedPayloadDate(next.from) ?? "") : "",
                    to: next?.to ? (renderFormattedPayloadDate(next.to) ?? "") : "",
                  },
                })
              }
              placeholder={{ from: "From", to: "To" }}
            />
            {(dateRange.from || dateRange.to) && (
              <button
                type="button"
                onClick={() => setDateRanges({ ...dateRanges, [tab]: { from: "", to: "" } })}
                className="text-12 text-accent-primary hover:underline"
              >
                Clear dates
              </button>
            )}
          </div>
        </div>
        <QaAppliedFilters groups={filterGroups} value={filters} onChange={setFilters} />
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
              : tab === "mine" && !filtered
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
