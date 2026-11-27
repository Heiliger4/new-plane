import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import useSWR from "swr";
import {
  CalendarClock,
  Check,
  ClipboardCheck,
  Download,
  FileSpreadsheet,
  Inbox,
  ListChecks,
  UserRound,
  X,
} from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Input, Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// services
import type { TApprovalsTab, TDeadlineChange, TDelayCase } from "@/services/deadline.service";
import { deadlineService } from "@/services/deadline.service";
// local
import { DelayCaseModal } from "./case-view";
import { CaseStatusBadge } from "./status-badge";
import { ACTING_AS_LABEL, formatDate } from "./labels";
import { refreshApprovals, useApprovalsSummary, useSeenApprovals } from "./use-approvals";

type TTab = TApprovalsTab | "deadline_changes";

const errorMessage = (error: unknown) =>
  (error as { error?: string } | undefined)?.error ?? "Something went wrong. Try again.";

function CaseRow(props: { delayCase: TDelayCase; tab: TTab; onOpen: () => void }) {
  const { delayCase, tab, onOpen } = props;
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 border-t border-subtle px-4 py-3 text-left first:border-t-0 hover:bg-layer-1"
    >
      <span className="min-w-0 flex-1">
        <span className="block truncate text-13 font-medium text-primary">
          {delayCase.issue_identifier} · {delayCase.issue_name}
        </span>
        <span className="block text-12 text-tertiary">
          {tab === "mine" ? "You" : delayCase.developer_name} missed {formatDate(delayCase.missed_date)} ·{" "}
          {delayCase.days_late} day{delayCase.days_late === 1 ? "" : "s"} late
          {tab === "waiting" && delayCase.acting_as
            ? ` · you decide as ${ACTING_AS_LABEL[delayCase.acting_as] ?? delayCase.acting_as}`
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

function DeadlineChangeRow(props: { workspaceSlug: string; change: TDeadlineChange; onDone: () => void }) {
  const { workspaceSlug, change, onDone } = props;
  const [comment, setComment] = useState("");
  const [saving, setSaving] = useState<string | null>(null);

  const decide = async (decision: "approve" | "reject") => {
    setSaving(decision);
    try {
      await deadlineService.decideDeadlineChange(workspaceSlug, change.id, { decision, comment });
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: decision === "approve" ? "Due date approved" : "Due date change rejected",
        message: "Recorded with your comment.",
      });
      await refreshApprovals(workspaceSlug);
      onDone();
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: errorMessage(error) });
    } finally {
      setSaving(null);
    }
  };

  return (
    <div className="flex flex-col gap-2 border-t border-subtle px-4 py-3 first:border-t-0 md:flex-row md:items-center">
      <div className="min-w-0 flex-1">
        <p className="truncate text-13 font-medium text-primary">
          {change.issue_identifier} · {change.issue_name}
        </p>
        <p className="text-12 text-tertiary">
          {change.requested_by_name} moved the due date from {formatDate(change.previous_date)} to{" "}
          <span className="font-medium text-secondary">{formatDate(change.target_date)}</span>
        </p>
      </div>
      <Input
        value={comment}
        onChange={(event) => setComment(event.target.value)}
        placeholder="Comment (required)"
        className="w-full md:w-60"
      />
      <div className="flex gap-2">
        <Button
          variant="secondary"
          size="sm"
          disabled={!comment.trim() || saving !== null}
          loading={saving === "reject"}
          onClick={() => void decide("reject")}
          prependIcon={<X className="size-3.5" />}
        >
          Reject
        </Button>
        <Button
          variant="primary"
          size="sm"
          disabled={!comment.trim() || saving !== null}
          loading={saving === "approve"}
          onClick={() => void decide("approve")}
          prependIcon={<Check className="size-3.5" />}
        >
          Approve
        </Button>
      </div>
    </div>
  );
}

/**
 * Approvals: one page for everyone, showing what waits on you for every role you hold (team lead, director, CTO,
 * admin), your own delays to justify, your past decisions, all cases (admins, directors, CTOs) and due date changes.
 */
export const ApprovalsRoot = observer(function ApprovalsRoot(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const router = useAppRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { data: summary, isLoading: summaryLoading } = useApprovalsSummary(workspaceSlug);
  // a tab's count shows only what the person hasn't seen yet
  const { unseen, markSeen } = useSeenApprovals(workspaceSlug);
  const [statusFilter, setStatusFilter] = useState("open");

  const tabs: { key: TTab; label: string; icon: typeof Inbox; count?: number; show: boolean }[] = [
    { key: "waiting", label: "Waiting on me", icon: Inbox, count: unseen(summary?.waiting_on_me_ids), show: true },
    { key: "mine", label: "My delays", icon: UserRound, count: unseen(summary?.to_justify_ids), show: true },
    { key: "decided", label: "Decided by me", icon: ClipboardCheck, show: !!summary?.is_approver },
    { key: "all", label: "All cases", icon: ListChecks, show: !!summary?.can_see_all },
    {
      key: "deadline_changes",
      label: "Due date changes",
      icon: CalendarClock,
      count: unseen(summary?.deadline_change_ids),
      show: !!summary?.is_approver,
    },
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

  const listKey =
    tab === "deadline_changes"
      ? `APPROVALS_LIST_${workspaceSlug}_changes`
      : `APPROVALS_LIST_${workspaceSlug}_${tab}_${tab === "all" ? statusFilter : ""}`;
  const {
    data: list,
    isLoading,
    mutate,
  } = useSWR(listKey, async (): Promise<{ cases: TDelayCase[]; changes: TDeadlineChange[] }> => {
    if (tab === "deadline_changes") {
      const { changes } = await deadlineService.listDeadlineChanges(workspaceSlug);
      return { cases: [], changes };
    }
    const filters: Record<string, string> = tab === "all" && statusFilter !== "any" ? { status: statusFilter } : {};
    const { cases } = await deadlineService.listCases(workspaceSlug, tab, filters);
    return { cases, changes: [] };
  });

  // what's on the open tab now counts as seen (the sidebar and tab counts drop to what's new)
  const shownIds = list ? [...list.cases.map((item) => item.id), ...list.changes.map((item) => item.id)] : [];
  const shownKey = shownIds.join(",");
  useEffect(() => {
    if (shownIds.length) markSeen(shownIds);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shownKey]);

  if (!summaryLoading && summary && !summary.enabled && summary.is_admin) {
    return (
      <div className="mx-auto max-w-md p-8 text-center">
        <span className="mx-auto mb-3 grid size-12 place-items-center rounded-2xl bg-accent-subtle">
          <CalendarClock className="size-6 text-accent-primary" />
        </span>
        <p className="text-15 font-medium text-primary">Deadline approvals are off</p>
        <p className="mt-1 text-13 text-tertiary">Switch them on to start tracking missed deadlines.</p>
        <Link href={`/${workspaceSlug}/settings/notifications`} className="mt-4 inline-block">
          <Button variant="primary" size="sm">
            Open settings
          </Button>
        </Link>
      </div>
    );
  }

  if (!summaryLoading && summary && !summary.show) {
    return (
      <div className="mx-auto max-w-xl p-8 text-center">
        <CalendarClock className="mx-auto mb-2 size-8 text-tertiary" />
        <p className="text-14 font-medium text-primary">Nothing to approve</p>
        <p className="mt-1 text-13 text-tertiary">
          {summary.enabled
            ? "Delay justifications and due date changes that wait on you will show here."
            : "Deadline approvals are off in this workspace. Admins switch them on in Settings, Notifications."}
        </p>
      </div>
    );
  }

  const cases = list?.cases ?? [];
  const changes = list?.changes ?? [];

  return (
    <div className="flex h-full w-full flex-col gap-4 overflow-y-auto p-4 sm:p-6">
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
      {tab === "all" && (
        <div className="flex flex-wrap gap-1.5">
          {[
            { key: "open", label: "Open" },
            { key: "approved", label: "Approved" },
            { key: "rejected", label: "Rejected" },
            { key: "any", label: "Everything" },
          ].map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => setStatusFilter(option.key)}
              className={cn("rounded-md border px-2 py-1 text-12", {
                "border-accent-strong bg-accent-subtle text-accent-primary": statusFilter === option.key,
                "border-subtle text-secondary hover:bg-layer-1": statusFilter !== option.key,
              })}
            >
              {option.label}
            </button>
          ))}
        </div>
      )}
      <div className="overflow-hidden rounded-xl border border-subtle bg-surface-1">
        {isLoading || !list ? (
          <Loader className="space-y-2 p-4">
            <Loader.Item height="44px" />
            <Loader.Item height="44px" />
          </Loader>
        ) : tab === "deadline_changes" ? (
          changes.length === 0 ? (
            <p className="px-4 py-8 text-center text-13 text-tertiary">No due date changes wait for you.</p>
          ) : (
            changes.map((change) => (
              <DeadlineChangeRow
                key={change.id}
                workspaceSlug={workspaceSlug}
                change={change}
                onDone={() => void mutate()}
              />
            ))
          )
        ) : cases.length === 0 ? (
          <p className="px-4 py-8 text-center text-13 text-tertiary">
            {tab === "waiting"
              ? "Nothing waits on you."
              : tab === "mine"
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
