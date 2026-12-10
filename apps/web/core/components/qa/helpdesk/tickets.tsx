import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Plus, Search } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { Loader } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaStatusPill } from "../bug-status";
import { CALLER_CHANNELS, qaPath } from "../constants";
import { inputClass } from "../helpers";
import { QaOptionBadge } from "../option-badge";
import { useQaTracker } from "../tracker-context";
import { useQaPermissions } from "../use-qa";
import { SlaTimer, useNow } from "./inbox";

type Props = { workspaceSlug: string; projectId: string };
type TShow = "open" | "solved" | "all";

const SHOW: { key: TShow; label: string }[] = [
  { key: "open", label: "Open" },
  { key: "solved", label: "Solved" },
  { key: "all", label: "All" },
];

const channelName = (value: string) => CALLER_CHANNELS.find((c) => c.value === value)?.label ?? value;

/** Issue tracker → Tickets, for a help desk tracker: every ticket, searchable, with its caller and timer. */
export const QaHelpdeskTickets = observer(function QaHelpdeskTickets(props: Props) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const { tracker } = useQaTracker();
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "issues");
  const [show, setShow] = useState<TShow>("open");
  const [query, setQuery] = useState("");
  const now = useNow();
  const { data } = useSWR(
    tracker ? `QA_INBOX_${projectId}_${tracker.id}_all` : null,
    () => qaService.inbox(workspaceSlug, projectId, "all"),
    { refreshInterval: 30000 }
  );

  const tickets = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data?.tickets ?? []).filter(
      (t) =>
        (show === "all" || (show === "solved") === t.solved) &&
        (!q || [t.key, t.title, t.caller_name, t.caller_phone].some((v) => v?.toLowerCase().includes(q)))
    );
  }, [data, show, query]);
  const counts = {
    open: data?.counts.open,
    solved: data?.counts.solved,
    all: data?.counts.all,
  };

  return (
    <div className="flex flex-col gap-4 px-page-x py-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded-md border border-subtle p-0.5" role="tablist" aria-label="Show">
          {SHOW.map(({ key, label }) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={show === key}
              onClick={() => setShow(key)}
              className={cn(
                "flex items-center gap-1.5 rounded px-3 py-1 text-12",
                show === key ? "bg-layer-1 font-medium text-primary" : "text-secondary hover:text-primary"
              )}
            >
              {label}
              <span className="text-11 text-tertiary tabular-nums">{counts[key] ?? ""}</span>
            </button>
          ))}
        </div>
        <div className="relative w-full max-w-xs">
          <Search className="absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-tertiary" />
          <input
            className={cn(inputClass, "h-8 pl-8")}
            value={query}
            placeholder="Search"
            aria-label="Search tickets"
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        {canEdit && (
          <Button
            className="ml-auto"
            variant="primary"
            prependIcon={<Plus className="size-3.5" />}
            onClick={() => router.push(qaPath(workspaceSlug, projectId, "defects/new"))}
          >
            Ticket
          </Button>
        )}
      </div>

      {!data ? (
        <Loader className="space-y-2">
          <Loader.Item height="40px" />
          <Loader.Item height="40px" />
          <Loader.Item height="40px" />
        </Loader>
      ) : (
        <div className="overflow-hidden rounded-lg border border-subtle">
          <div
            className="hidden items-center gap-3 border-b border-subtle bg-layer-1 px-4 py-2 text-11 font-medium tracking-wide text-tertiary uppercase md:flex"
            aria-hidden="true"
          >
            <span className="w-16">Ticket</span>
            <span className="flex-1">Subject</span>
            <span className="hidden w-40 lg:block">Caller</span>
            <span className="w-20">Priority</span>
            <span className="w-32">Status</span>
            <span className="w-16 text-right">Due</span>
            <span className="w-16 text-right">Agent</span>
            <span className="hidden w-20 text-right xl:block">Opened</span>
          </div>
          {tickets.length ? (
            tickets.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => router.push(qaPath(workspaceSlug, projectId, `defects/bugs/${t.id}`))}
                className="flex w-full items-center gap-3 border-b border-subtle px-4 py-2.5 text-left text-13 last:border-b-0 hover:bg-layer-1"
              >
                <span className="flex w-16 flex-shrink-0 items-center gap-1.5 text-12 font-medium text-accent-primary">
                  {!t.replied && !t.solved && (
                    <span className="size-1.5 rounded-full bg-accent-primary" title="No reply yet" />
                  )}
                  {t.key}
                </span>
                <span className="min-w-0 flex-1 truncate text-primary">{t.title}</span>
                <span className="hidden w-40 min-w-0 flex-col lg:flex">
                  <span className="truncate text-12 text-primary">{t.caller_name || "—"}</span>
                  {(t.caller_phone || t.caller_channel) && (
                    <span className="truncate text-11 text-tertiary">
                      {[t.caller_phone, t.caller_channel && channelName(t.caller_channel)].filter(Boolean).join(" · ")}
                    </span>
                  )}
                </span>
                <span className="w-20 text-12">
                  <QaOptionBadge kind="priority" value={t.priority} />
                </span>
                <span className="w-32">
                  <QaStatusPill status={t.status} />
                </span>
                <span className="flex w-16 justify-end">
                  {t.solved ? <span className="text-12 text-tertiary">—</span> : <SlaTimer sla={t.sla} now={now} />}
                </span>
                <span className="flex w-16 justify-end">
                  {t.assignee_ids.length ? (
                    <ButtonAvatars showTooltip userIds={t.assignee_ids} size="md" />
                  ) : (
                    <span className="text-12 text-tertiary">—</span>
                  )}
                </span>
                <span className="hidden w-20 text-right text-12 text-tertiary xl:block">
                  {renderFormattedDate(t.created_at)}
                </span>
              </button>
            ))
          ) : (
            <p className="p-8 text-center text-13 text-tertiary">{query.trim() ? "No matches" : "No tickets"}</p>
          )}
        </div>
      )}
    </div>
  );
});
