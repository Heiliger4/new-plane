import { useEffect, useMemo, useRef, useState } from "react";
import { sortBy } from "lodash-es";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import {
  AlertTriangle,
  BookPlus,
  CheckCircle2,
  Inbox,
  Plus,
  Search,
  Settings2,
  User,
  UserPlus,
  UserX,
  Zap,
} from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaBug, TQaHelpdeskQueue, TQaSla, TQaTicket } from "@plane/types";
import { Loader } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useUser } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaBugStatusControl, QaStatusPill } from "../bug-status";
import { CALLER_CHANNELS, qaPath } from "../constants";
import { QaEvidenceList } from "../evidence-list";
import { inputClass, qaToastError } from "../helpers";
import { QaOptionBadge } from "../option-badge";
import { QaSelect } from "../select";
import { useQaTracker } from "../tracker-context";
import { useQaMembers, useQaPermissions } from "../use-qa";
import { QaMacrosModal, useQaMacros } from "./macros";

type Props = { workspaceSlug: string; projectId: string };

const QUEUES: { key: TQaHelpdeskQueue; label: string; icon: typeof Inbox }[] = [
  { key: "open", label: "Open", icon: Inbox },
  { key: "unassigned", label: "Unassigned", icon: UserX },
  { key: "mine", label: "Mine", icon: User },
  { key: "urgent", label: "Urgent", icon: Zap },
  { key: "breaching", label: "Breaching", icon: AlertTriangle },
  { key: "solved", label: "Solved", icon: CheckCircle2 },
];

const inboxKey = (projectId: string, trackerId: string | undefined, queue: string) =>
  `QA_INBOX_${projectId}_${trackerId}_${queue}`;
const threadKey = (bugId: string) => `QA_TICKET_THREAD_${bugId}`;
export const faqKey = (projectId: string, trackerId: string | undefined) => `QA_FAQ_${projectId}_${trackerId}`;

/** A request from the inbox's keyboard to start writing a reply or a note. */
type TCompose = { kind: "reply" | "note"; at: number };

/** Typing in a field: the inbox's keys stay out of the way. */
const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement &&
  (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));

/** "12m", "3h 5m", "2d" (and "-" when past) */
export const span = (minutes: number) => {
  const sign = minutes < 0 ? "-" : "";
  const m = Math.abs(Math.round(minutes));
  if (m < 60) return `${sign}${m}m`;
  if (m < 60 * 24) return `${sign}${Math.floor(m / 60)}h${m % 60 ? ` ${m % 60}m` : ""}`;
  return `${sign}${Math.floor(m / (60 * 24))}d`;
};

/** Minutes ticking, so timers count down while the page is open. */
export const useNow = () => {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 30000);
    return () => clearInterval(id);
  }, []);
  return now;
};

const SLA_CLASS: Record<string, string> = {
  ok: "bg-success-subtle text-success-primary",
  warn: "bg-warning-subtle text-warning-primary",
  breached: "bg-danger-subtle text-danger-primary",
};

/** A ticket's next SLA timer: time left (or over), coloured by how close it is. */
export function SlaTimer(props: { sla: TQaSla; now: number }) {
  const { sla, now } = props;
  if (!sla.state || !sla.due_at) return null;
  const left = (new Date(sla.due_at).getTime() - now) / 60000;
  const state = left < 0 ? "breached" : sla.state;
  const first = sla.due_at === sla.first_response_due;
  return (
    <span
      className={cn("rounded px-1.5 py-0.5 text-11 font-medium whitespace-nowrap tabular-nums", SLA_CLASS[state])}
      title={first ? "First reply due" : "Resolve due"}
    >
      {span(left)}
    </span>
  );
}

function TicketRow(props: { ticket: TQaTicket; active: boolean; now: number; onOpen: () => void }) {
  const { ticket, active, now, onOpen } = props;
  return (
    <button
      type="button"
      data-ticket-id={ticket.id}
      onClick={onOpen}
      className={cn(
        "flex w-full flex-col gap-1 border-b border-subtle px-3 py-2.5 text-left hover:bg-layer-1",
        active && "bg-layer-1 shadow-[inset_2px_0_0_var(--color-accent-primary)]"
      )}
    >
      <span className="flex items-center gap-2">
        {!ticket.replied && !ticket.solved && (
          <span className="size-1.5 flex-shrink-0 rounded-full bg-accent-primary" title="No reply yet" />
        )}
        <span className="text-11 text-tertiary">{ticket.key}</span>
        <span className="min-w-0 flex-1 truncate text-13 font-medium text-primary">{ticket.title}</span>
        <SlaTimer sla={ticket.sla} now={now} />
      </span>
      <span className="flex items-center gap-2 text-12 text-tertiary">
        <span className="min-w-0 flex-1 truncate">{ticket.caller_name || "—"}</span>
        <QaOptionBadge kind="priority" value={ticket.priority} />
        <QaStatusPill status={ticket.status} />
      </span>
    </button>
  );
}

/** The caller: who, how and their account, edited in place. */
function CallerCard(props: { bug: TQaBug; canEdit: boolean; onSave: (data: Partial<TQaBug>) => Promise<void> }) {
  const { bug, canEdit, onSave } = props;
  const field = (key: "caller_name" | "caller_phone" | "caller_account", placeholder: string) => (
    <input
      key={`${bug.id}-${key}`}
      className={cn(inputClass, "h-7 text-12")}
      defaultValue={bug[key] ?? ""}
      placeholder={placeholder}
      aria-label={placeholder}
      disabled={!canEdit}
      onBlur={(e) => {
        const value = e.target.value.trim();
        if (value !== (bug[key] ?? "")) void onSave({ [key]: value });
      }}
    />
  );
  return (
    <div className="flex flex-col gap-2 rounded-lg border border-subtle p-3">
      <span className="text-11 font-semibold tracking-wide text-tertiary uppercase">Caller</span>
      <div className="grid grid-cols-2 gap-2">
        {field("caller_name", "Name")}
        {field("caller_phone", "Phone")}
        {field("caller_account", "Account")}
        <QaSelect
          ariaLabel="Channel"
          value={bug.caller_channel ?? ""}
          placeholder="Channel"
          disabled={!canEdit}
          onChange={(value) => void onSave({ caller_channel: value })}
          options={CALLER_CHANNELS}
        />
      </div>
    </div>
  );
}

/**
 * One ticket: its conversation and a composer (reply, note, macro, FAQ answer), its timer, status, caller,
 * assignees and the caller's other tickets. The inbox shows it beside the list; a ticket's own page shows it alone.
 */
export const QaTicketView = observer(function QaTicketView(
  props: Props & {
    bugId: string;
    onChanged?: () => void;
    onOpen?: (id: string) => void;
    compose?: TCompose | null;
    /** buttons for the header (the ticket's own page: edit, delete) */
    actions?: React.ReactNode;
  }
) {
  const { workspaceSlug, projectId, bugId, compose } = props;
  const router = useAppRouter();
  const onChanged = () => props.onChanged?.();
  const onOpen = (id: string) =>
    props.onOpen ? props.onOpen(id) : router.push(qaPath(workspaceSlug, projectId, `defects/bugs/${id}`));
  const { data: currentUser } = useUser();
  const { tracker } = useQaTracker();
  const { data: faqs = [] } = useSWR(tracker ? faqKey(projectId, tracker.id) : null, () =>
    qaService.listFaq(workspaceSlug, projectId)
  );
  const composer = useRef<HTMLTextAreaElement>(null);
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "issues");
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const { data: bug, mutate: mutateBug } = useSWR(`QA_BUG_${bugId}`, () =>
    qaService.getBug(workspaceSlug, projectId, bugId)
  );
  const { data: thread, mutate: mutateThread } = useSWR(threadKey(bugId), () =>
    qaService.ticketThread(workspaceSlug, projectId, bugId)
  );
  const macros = useQaMacros(workspaceSlug, projectId);
  const [kind, setKind] = useState<"reply" | "note">("reply");
  const [body, setBody] = useState("");
  const [macroId, setMacroId] = useState("");
  const [sending, setSending] = useState(false);
  const now = useNow();
  // R / N in the inbox: start a reply or a note
  useEffect(() => {
    if (!compose) return;
    setKind(compose.kind);
    composer.current?.focus();
  }, [compose]);

  if (!bug || !thread)
    return (
      <Loader className="space-y-3 p-4">
        <Loader.Item height="40px" />
        <Loader.Item height="200px" />
      </Loader>
    );

  const save = async (data: Partial<TQaBug>) => {
    try {
      await qaService.updateBug(workspaceSlug, projectId, bug.id, data);
      await mutateBug();
      onChanged();
    } catch (error) {
      qaToastError(error);
    }
  };

  const send = async () => {
    setSending(true);
    try {
      const next = await qaService.sendTicketMessage(workspaceSlug, projectId, bug.id, {
        kind,
        body,
        ...(macroId ? { macro_id: macroId } : {}),
      });
      await mutateThread(next, { revalidate: false });
      setBody("");
      setMacroId("");
      if (macroId) await mutateBug();
      onChanged();
    } catch (error) {
      qaToastError(error);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center gap-3 border-b border-subtle px-4 py-3">
        <div className="min-w-0 flex-1">
          <Link
            href={qaPath(workspaceSlug, projectId, `defects/bugs/${bug.id}`)}
            className="text-11 text-tertiary hover:text-primary"
          >
            {bug.key}
          </Link>
          <h2 className="truncate text-16 font-semibold text-primary">{bug.title}</h2>
        </div>
        <SlaTimer sla={thread.sla} now={now} />
        <QaOptionBadge kind="priority" value={bug.priority} />
        {props.actions}
      </div>

      <div className="flex min-h-0 flex-1">
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="vertical-scrollbar flex scrollbar-sm min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
            {bug.description && (
              <div className="rounded-lg bg-layer-1 p-3 text-13 whitespace-pre-wrap text-secondary">
                {bug.description}
              </div>
            )}
            {thread.messages.map((message) => (
              <div
                key={message.id}
                className={cn(
                  "max-w-[85%] rounded-lg border p-3 text-13 whitespace-pre-wrap",
                  message.kind === "note"
                    ? "self-end border-warning-subtle bg-warning-subtle text-primary"
                    : "self-start border-subtle bg-surface-1 text-primary"
                )}
              >
                <div className="mb-1 flex items-center gap-2 text-11 text-tertiary">
                  <span className="font-medium text-secondary">{nameOf(message.created_by_id)}</span>
                  {message.kind === "note" && <span>Internal</span>}
                  <span>{new Date(message.created_at).toLocaleString()}</span>
                  {message.kind === "reply" && canEdit && (
                    <Link
                      href={qaPath(
                        workspaceSlug,
                        projectId,
                        `faq?new=1&q=${encodeURIComponent(bug.title)}&a=${encodeURIComponent(message.body)}`
                      )}
                      className="ml-auto flex items-center gap-1 text-tertiary hover:text-primary"
                      title="Turn into FAQ"
                    >
                      <BookPlus className="size-3" />
                      FAQ
                    </Link>
                  )}
                </div>
                {message.body}
              </div>
            ))}
          </div>
          {canEdit && (
            <div className="flex flex-col gap-2 border-t border-subtle p-3">
              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-md border border-subtle p-0.5" role="tablist" aria-label="Kind">
                  {(["reply", "note"] as const).map((k) => (
                    <button
                      key={k}
                      type="button"
                      role="tab"
                      aria-selected={kind === k}
                      onClick={() => setKind(k)}
                      className={cn(
                        "rounded px-2.5 py-0.5 text-12",
                        kind === k
                          ? k === "note"
                            ? "bg-warning-subtle font-medium text-warning-primary"
                            : "bg-layer-1 font-medium text-primary"
                          : "text-secondary"
                      )}
                    >
                      {k === "reply" ? "Reply" : "Note"}
                    </button>
                  ))}
                </div>
                <QaSelect
                  ariaLabel="Macro"
                  variant="inline"
                  prefix="Macro"
                  value={macroId}
                  placeholder="None"
                  onChange={(id) => {
                    setMacroId(id);
                    const macro = macros.find((m) => m.id === id);
                    if (macro) {
                      setKind(macro.kind);
                      if (macro.body) setBody(macro.body);
                    }
                  }}
                  options={[{ value: "", label: "None" }, ...macros.map((m) => ({ value: m.id, label: m.name }))]}
                />
                {faqs.length > 0 && (
                  <QaSelect
                    ariaLabel="FAQ answer"
                    variant="inline"
                    prefix="FAQ"
                    value=""
                    placeholder="Insert"
                    onChange={(id) => {
                      const faq = faqs.find((f) => f.id === id);
                      if (!faq) return;
                      setBody((text) => (text.trim() ? `${text.trimEnd()}\n\n${faq.answer}` : faq.answer));
                      composer.current?.focus();
                      // counted, so the most used answers come first
                      qaService.faqUsed(workspaceSlug, projectId, faq.id).catch(() => undefined);
                    }}
                    options={sortBy(faqs, (f) => -f.use_count).map((f) => ({
                      value: f.id,
                      label: f.question,
                      badge: f.topic ? <span className="text-11 text-tertiary">{f.topic}</span> : undefined,
                    }))}
                  />
                )}
              </div>
              <textarea
                ref={composer}
                className={cn(inputClass, kind === "note" && "bg-warning-subtle")}
                rows={3}
                value={body}
                placeholder={kind === "reply" ? "Reply to the caller" : "Internal note"}
                aria-label="Message"
                onChange={(e) => setBody(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && (body.trim() || macroId)) void send();
                }}
              />
              <div className="flex justify-end">
                <Button
                  variant="primary"
                  size="sm"
                  loading={sending}
                  disabled={!body.trim() && !macroId}
                  onClick={() => void send()}
                >
                  {kind === "reply" ? "Send" : "Add note"}
                </Button>
              </div>
            </div>
          )}
        </div>
        <aside className="vertical-scrollbar hidden scrollbar-sm w-72 flex-shrink-0 flex-col gap-3 overflow-y-auto border-l border-subtle p-3 lg:flex">
          <div className="rounded-lg border border-subtle p-3">
            <QaBugStatusControl
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              bugId={bug.id}
              status={bug.status}
              disabled={!canEdit}
              allowedStatusIds={bug.allowed_status_ids}
              canChange={bug.can_change ?? true}
              onChanged={() => {
                void mutateBug();
                void mutateThread();
                onChanged();
              }}
            />
          </div>
          <CallerCard bug={bug} canEdit={canEdit} onSave={save} />
          {bug.evidence.length > 0 && (
            <div className="flex flex-col gap-2">
              <span className="text-11 text-tertiary">Attachments</span>
              <QaEvidenceList evidence={bug.evidence} />
            </div>
          )}
          {thread.caller_tickets.length > 0 && (
            <div className="flex flex-col gap-1">
              <span className="text-11 text-tertiary">Past tickets</span>
              {thread.caller_tickets.map((other) => (
                <button
                  key={other.id}
                  type="button"
                  onClick={() => onOpen(other.id)}
                  className="flex items-center gap-2 rounded px-1 py-0.5 text-left text-12 hover:bg-layer-1"
                >
                  <span className="text-tertiary">{other.key}</span>
                  <span className="min-w-0 flex-1 truncate text-secondary">{other.title}</span>
                  <QaStatusPill status={other.status} />
                </button>
              ))}
            </div>
          )}
          <div className="flex flex-col gap-1.5 rounded-lg border border-subtle p-3 text-12">
            <span className="text-11 font-semibold tracking-wide text-tertiary uppercase">Assigned</span>
            {bug.assignee_ids.length ? (
              <ButtonAvatars showTooltip userIds={bug.assignee_ids} size="sm" />
            ) : (
              <span className="text-tertiary">No one</span>
            )}
            {canEdit && currentUser && !bug.assignee_ids.includes(currentUser.id) && (
              <Button
                variant="secondary"
                size="sm"
                className="mt-1 w-fit"
                prependIcon={<UserPlus />}
                onClick={() => void save({ assignee_ids: [...bug.assignee_ids, currentUser.id] })}
              >
                Assign to me
              </Button>
            )}
            <span className="mt-1 text-tertiary">Opened {renderFormattedDate(bug.created_at)}</span>
          </div>
        </aside>
      </div>
    </div>
  );
});

/** Issue tracker → Inbox, for a help desk tracker: queues, tickets with SLA timers, and the open ticket. */
export const QaHelpdeskInbox = observer(function QaHelpdeskInbox(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { tracker } = useQaTracker();
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "issues");
  const [queue, setQueue] = useState<TQaHelpdeskQueue>("open");
  const [openId, setOpenId] = useState<string | null>(null);
  const [managing, setManaging] = useState(false);
  const now = useNow();
  const { data, mutate } = useSWR(
    tracker ? inboxKey(projectId, tracker.id, queue) : null,
    () => qaService.inbox(workspaceSlug, projectId, queue),
    { refreshInterval: 30000, keepPreviousData: true }
  );
  const [query, setQuery] = useState("");
  const [compose, setCompose] = useState<TCompose | null>(null);
  // another ticket starts without a composer request
  const open = (id: string | null) => {
    setCompose(null);
    setOpenId(id);
  };
  const tickets = useMemo(() => {
    const q = query.trim().toLowerCase();
    const all = data?.tickets ?? [];
    if (!q) return all;
    return all.filter((t) => [t.key, t.title, t.caller_name, t.caller_phone].some((v) => v?.toLowerCase().includes(q)));
  }, [data, query]);
  // the first ticket opens by itself
  useEffect(() => {
    if (!openId && tickets.length) setOpenId(tickets[0].id);
  }, [openId, tickets]);
  // J / K move through the tickets, R starts a reply, N a note
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || typing(event.target)) return;
      const key = event.key.toLowerCase();
      if (key === "j" || key === "k") {
        const at = tickets.findIndex((t) => t.id === openId);
        const next = tickets[Math.min(Math.max(at + (key === "j" ? 1 : -1), 0), tickets.length - 1)];
        if (!next) return;
        event.preventDefault();
        setCompose(null);
        setOpenId(next.id);
        document.querySelector(`[data-ticket-id="${next.id}"]`)?.scrollIntoView({ block: "nearest" });
      } else if ((key === "r" || key === "n") && openId && canEdit) {
        event.preventDefault();
        setCompose({ kind: key === "r" ? "reply" : "note", at: Date.now() });
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tickets, openId, canEdit]);

  return (
    <div className="flex min-h-0 flex-1">
      <nav className="flex w-44 flex-shrink-0 flex-col gap-0.5 border-r border-subtle p-2" aria-label="Queues">
        {QUEUES.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            onClick={() => {
              setQueue(key);
              open(null);
            }}
            aria-current={queue === key ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-md px-2 py-1.5 text-13",
              queue === key ? "bg-layer-1 font-medium text-primary" : "text-secondary hover:bg-layer-1"
            )}
          >
            <Icon
              className={cn(
                "size-3.5",
                key === "breaching" && (data?.counts.breaching ?? 0) > 0 && "text-danger-primary"
              )}
            />
            <span className="flex-1 text-left">{label}</span>
            <span className="text-11 text-tertiary tabular-nums">{data?.counts[key] ?? ""}</span>
          </button>
        ))}
        {canEdit && (
          <div className="mt-auto flex flex-col gap-1 pt-2">
            <Link href={qaPath(workspaceSlug, projectId, "defects/new")} className="w-full">
              <Button variant="primary" size="sm" prependIcon={<Plus />} className="w-full">
                Ticket
              </Button>
            </Link>
            <Button variant="secondary" size="sm" prependIcon={<Settings2 />} onClick={() => setManaging(true)}>
              Macros
            </Button>
          </div>
        )}
      </nav>

      <div className="flex w-80 flex-shrink-0 flex-col border-r border-subtle">
        <div className="relative border-b border-subtle p-2">
          <Search className="absolute top-1/2 left-4 size-3.5 -translate-y-1/2 text-tertiary" />
          <input
            className={cn(inputClass, "h-8 pl-8")}
            value={query}
            placeholder="Search"
            aria-label="Search tickets"
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") setQuery("");
            }}
          />
        </div>
        <div className="vertical-scrollbar scrollbar-sm min-h-0 flex-1 overflow-y-auto">
          {!data ? (
            <Loader className="space-y-2 p-3">
              <Loader.Item height="48px" />
              <Loader.Item height="48px" />
            </Loader>
          ) : tickets.length ? (
            tickets.map((ticket) => (
              <TicketRow
                key={ticket.id}
                ticket={ticket}
                now={now}
                active={ticket.id === openId}
                onOpen={() => open(ticket.id)}
              />
            ))
          ) : (
            <p className="p-6 text-center text-13 text-tertiary">{query.trim() ? "No matches" : "No tickets"}</p>
          )}
        </div>
      </div>

      {openId ? (
        <QaTicketView
          key={openId}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          bugId={openId}
          compose={compose}
          onOpen={open}
          onChanged={() => void mutate()}
        />
      ) : (
        <div className="flex flex-1 items-center justify-center text-13 text-tertiary">Pick a ticket</div>
      )}

      <QaMacrosModal
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        isOpen={managing}
        onClose={() => setManaging(false)}
      />
    </div>
  );
});
