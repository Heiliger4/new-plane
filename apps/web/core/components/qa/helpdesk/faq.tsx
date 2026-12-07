import { useEffect, useMemo, useRef, useState } from "react";
import { sortBy } from "lodash-es";
import { observer } from "mobx-react";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
import { Check, ChevronRight, Copy, MessageCircleQuestion, Pencil, Plus, Search, Trash2, X } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaFaq } from "@plane/types";
import { AlertModalCore, Loader } from "@plane/ui";
import { calculateTimeAgo, cn } from "@plane/utils";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { qaPath } from "../constants";
import { inputClass, labelClass, qaToastError, qaToastSuccess } from "../helpers";
import { useQaTracker } from "../tracker-context";
import { useQaPermissions } from "../use-qa";
import { DragHandle, useSortable } from "../workspace-settings";
import { faqKey } from "./inbox";

type Props = { workspaceSlug: string; projectId: string };
type Draft = Pick<TQaFaq, "question" | "answer" | "topic">;

/** The "All" topic; "" is the questions without one (Other). */
const ALL = "\u0000all";
const OTHER = "Other";

/** The text with the search's matches marked. */
function Highlight(props: { text: string; query: string }) {
  const { text, query } = props;
  const q = query.trim();
  if (!q) return <>{text}</>;
  // each piece keyed by where it starts in the text
  let at = 0;
  const parts = text.split(new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi")).map((part) => {
    const start = at;
    at += part.length;
    return { part, start };
  });
  return (
    <>
      {parts.map(({ part, start }) =>
        part.toLowerCase() === q.toLowerCase() ? (
          <mark key={start} className="rounded-sm bg-warning-subtle px-0.5 text-primary">
            {part}
          </mark>
        ) : (
          <span key={start}>{part}</span>
        )
      )}
    </>
  );
}

function FaqForm(props: {
  initial: Draft;
  topics: string[];
  isNew?: boolean;
  onCancel: () => void;
  onSave: (draft: Draft) => Promise<void>;
}) {
  const { initial, topics, isNew, onCancel, onSave } = props;
  const [draft, setDraft] = useState(initial);
  const [saving, setSaving] = useState(false);
  const ready = draft.question.trim() && draft.answer.trim();
  const submit = () => {
    if (!ready || saving) return;
    setSaving(true);
    void onSave({ question: draft.question.trim(), answer: draft.answer.trim(), topic: draft.topic.trim() }).finally(
      () => setSaving(false)
    );
  };
  return (
    <form
      className="shadow-sm flex flex-col gap-3 rounded-xl border border-strong bg-surface-1 p-4"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") onCancel();
        if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submit();
      }}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_200px]">
        <div>
          <label className={labelClass} htmlFor="qa-faq-question">
            Question
          </label>
          <input
            id="qa-faq-question"
            className={cn(inputClass, "text-14 font-medium")}
            value={draft.question}
            maxLength={500}
            onChange={(e) => setDraft((d) => ({ ...d, question: e.target.value }))}
          />
        </div>
        <div>
          <label className={labelClass} htmlFor="qa-faq-topic">
            Topic
          </label>
          <input
            id="qa-faq-topic"
            className={inputClass}
            list="qa-faq-topics"
            value={draft.topic}
            maxLength={64}
            placeholder={OTHER}
            onChange={(e) => setDraft((d) => ({ ...d, topic: e.target.value }))}
          />
          <datalist id="qa-faq-topics">
            {topics.map((t) => (
              <option key={t} value={t} />
            ))}
          </datalist>
        </div>
      </div>
      <div>
        <label className={labelClass} htmlFor="qa-faq-answer">
          Answer
        </label>
        <textarea
          id="qa-faq-answer"
          className={inputClass}
          rows={5}
          value={draft.answer}
          onChange={(e) => setDraft((d) => ({ ...d, answer: e.target.value }))}
        />
      </div>
      <div className="flex justify-end gap-2">
        <Button variant="secondary" size="sm" type="button" onClick={onCancel}>
          Cancel
        </Button>
        <Button variant="primary" size="sm" type="submit" loading={saving} disabled={!ready}>
          {isNew ? "Add" : "Save"}
        </Button>
      </div>
    </form>
  );
}

function IconButton(props: { label: string; onClick: () => void; danger?: boolean; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-label={props.label}
      title={props.label}
      onClick={(e) => {
        e.stopPropagation();
        props.onClick();
      }}
      className={cn(
        "grid size-7 place-items-center rounded-md text-tertiary hover:bg-layer-1",
        props.danger ? "hover:text-danger-primary" : "hover:text-primary"
      )}
    >
      {props.children}
    </button>
  );
}

/** Issue tracker → FAQ, for a help desk tracker: answers by topic, searchable, ready to copy or put in a reply. */
export const QaHelpdeskFaq = observer(function QaHelpdeskFaq(props: Props) {
  const { workspaceSlug, projectId } = props;
  const router = useAppRouter();
  const params = useSearchParams();
  const { tracker } = useQaTracker();
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "issues");
  const { data, mutate } = useSWR(tracker ? faqKey(projectId, tracker.id) : null, () =>
    qaService.listFaq(workspaceSlug, projectId)
  );
  const [query, setQuery] = useState("");
  const [topic, setTopic] = useState(ALL);
  const [editing, setEditing] = useState<string | "new" | null>(null);
  // a question started from a ticket's reply (?new=1&q=…&a=…)
  const [seed, setSeed] = useState<Draft | null>(null);
  const [openIds, setOpenIds] = useState<Set<string>>(new Set());
  const [copied, setCopied] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<TQaFaq | null>(null);
  const [renaming, setRenaming] = useState<{ from: string; to: string } | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (params?.get("new") !== "1" || !canEdit) return;
    setSeed({ question: params.get("q") ?? "", answer: params.get("a") ?? "", topic: "" });
    setEditing("new");
    router.replace(qaPath(workspaceSlug, projectId, "faq"));
  }, [params, canEdit, router, workspaceSlug, projectId]);

  // "/" jumps to the search
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (event.key !== "/" || target?.closest("input, textarea, [contenteditable=true]")) return;
      event.preventDefault();
      searchRef.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const faqs = useMemo(() => data ?? [], [data]);
  const topics = useMemo(
    () => sortBy([...new Set(faqs.map((f) => f.topic).filter(Boolean))], (t) => t.toLowerCase()),
    [faqs]
  );
  const hasOther = faqs.some((f) => !f.topic);
  const countOf = (t: string) => (t === ALL ? faqs.length : faqs.filter((f) => f.topic === t).length);
  const q = query.trim().toLowerCase();
  const searching = !!q;
  // a search looks in every topic
  const shown = faqs.filter(
    (f) =>
      (searching || topic === ALL || f.topic === topic) &&
      (!q || f.question.toLowerCase().includes(q) || f.answer.toLowerCase().includes(q))
  );
  const topicTitle = searching ? "Results" : topic === ALL ? "All questions" : topic || OTHER;

  // a topic left empty (its last question moved or deleted) falls back to All
  useEffect(() => {
    if (data && topic !== ALL && !faqs.some((f) => f.topic === topic)) setTopic(ALL);
  }, [data, faqs, topic]);

  const move = (from: number, to: number) => {
    const ids = faqs.map((f) => f.id);
    const fromId = shown[from]?.id;
    const toId = shown[to]?.id;
    if (!fromId || !toId) return;
    ids.splice(ids.indexOf(fromId), 1);
    ids.splice(ids.indexOf(toId) + (to > from ? 1 : 0), 0, fromId);
    const byId = new Map(faqs.map((f) => [f.id, f]));
    const next = ids.map((id) => byId.get(id)).filter((f): f is TQaFaq => !!f);
    mutate(qaService.orderFaq(workspaceSlug, projectId, ids), {
      optimisticData: next,
      rollbackOnError: true,
      revalidate: false,
    }).catch((error: unknown) => qaToastError(error));
  };
  const { item, handle } = useSortable(move);

  const toggle = (id: string) =>
    setOpenIds((ids) => {
      const next = new Set(ids);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const allOpen = shown.length > 0 && shown.every((f) => openIds.has(f.id));

  const copy = async (faq: TQaFaq) => {
    try {
      await navigator.clipboard.writeText(faq.answer);
      setCopied(faq.id);
      setTimeout(() => setCopied((id) => (id === faq.id ? null : id)), 1500);
    } catch (error) {
      qaToastError(error, "Not copied");
    }
  };

  const save = async (draft: Draft) => {
    try {
      if (editing === "new") {
        const made = await qaService.createFaq(workspaceSlug, projectId, draft);
        setOpenIds((ids) => new Set(ids).add(made.id));
        if (topic !== ALL && draft.topic !== topic) setTopic(draft.topic || ALL);
        qaToastSuccess("Question added");
      } else if (editing) await qaService.updateFaq(workspaceSlug, projectId, editing, draft);
      await mutate();
      setEditing(null);
      setSeed(null);
    } catch (error) {
      qaToastError(error);
    }
  };

  const rename = async () => {
    if (!renaming) return;
    const to = renaming.to.trim();
    if (to === renaming.from) {
      setRenaming(null);
      return;
    }
    try {
      await mutate(qaService.renameFaqTopic(workspaceSlug, projectId, renaming.from, to), { revalidate: false });
      if (topic === renaming.from) setTopic(to || ALL);
      setRenaming(null);
    } catch (error) {
      qaToastError(error);
    }
  };

  const remove = (id: string) => {
    const rest = faqs.filter((f) => f.id !== id);
    mutate(
      qaService.deleteFaq(workspaceSlug, projectId, id).then(() => rest),
      { optimisticData: rest, rollbackOnError: true, revalidate: false }
    ).catch((error: unknown) => qaToastError(error, "Not deleted"));
  };

  const topicButton = (key: string, label: string) => {
    const active = !searching && topic === key;
    if (renaming && renaming.from === key)
      return (
        <input
          key={key}
          className={cn(inputClass, "h-8")}
          value={renaming.to}
          aria-label="Topic name"
          // oxlint-disable-next-line jsx-a11y/no-autofocus -- the rename starts in the field
          autoFocus
          onChange={(e) => setRenaming({ ...renaming, to: e.target.value })}
          onBlur={() => void rename()}
          onKeyDown={(e) => {
            if (e.key === "Enter") void rename();
            if (e.key === "Escape") setRenaming(null);
          }}
        />
      );
    return (
      <div
        key={key || "other"}
        className={cn(
          "group flex items-center rounded-md",
          active ? "bg-layer-1 text-primary" : "text-secondary hover:bg-layer-1"
        )}
      >
        <button
          type="button"
          onClick={() => {
            setTopic(key);
            setQuery("");
          }}
          aria-current={active ? "page" : undefined}
          className={cn("flex min-w-0 flex-1 items-center gap-2 px-2.5 py-1.5 text-13", active && "font-medium")}
        >
          <span className="min-w-0 flex-1 truncate text-left">{label}</span>
          <span className="text-11 text-tertiary tabular-nums">{countOf(key)}</span>
        </button>
        {canEdit && key !== ALL && key !== "" && (
          <button
            type="button"
            aria-label={`Rename ${label}`}
            className="mr-1 hidden size-6 place-items-center rounded text-tertiary group-hover:grid hover:text-primary"
            onClick={() => setRenaming({ from: key, to: key })}
          >
            <Pencil className="size-3" />
          </button>
        )}
      </div>
    );
  };

  const searchBox = (className: string, withRef: boolean) => (
    <div className={cn("relative", className)}>
      <Search className="absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-tertiary" />
      <input
        ref={withRef ? searchRef : undefined}
        className={cn(inputClass, "h-8 pr-7 pl-8")}
        value={query}
        placeholder="Search"
        aria-label="Search FAQ"
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setQuery("");
        }}
      />
      {query && (
        <button
          type="button"
          aria-label="Clear search"
          className="absolute top-1/2 right-2 -translate-y-1/2 text-tertiary hover:text-primary"
          onClick={() => setQuery("")}
        >
          <X className="size-3.5" />
        </button>
      )}
    </div>
  );

  if (!data)
    return (
      <Loader className="flex gap-6 p-6">
        <Loader.Item height="240px" width="200px" />
        <Loader.Item height="240px" width="100%" />
      </Loader>
    );

  return (
    <div className="mx-auto flex w-full max-w-6xl gap-6 p-4 sm:p-6">
      <aside className="hidden w-56 flex-shrink-0 flex-col gap-3 md:flex">
        {searchBox("", true)}
        <nav className="flex flex-col gap-0.5" aria-label="Topics">
          {topicButton(ALL, "All")}
          {topics.map((t) => topicButton(t, t))}
          {hasOther && topics.length > 0 && topicButton("", OTHER)}
        </nav>
      </aside>

      <section className="flex min-w-0 flex-1 flex-col gap-3">
        <div className="flex items-center gap-3">
          <h2 className="min-w-0 truncate text-16 font-semibold text-primary">{topicTitle}</h2>
          <span className="text-13 text-tertiary tabular-nums">{shown.length}</span>
          <div className="ml-auto flex items-center gap-2">
            {shown.length > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setOpenIds(allOpen ? new Set() : new Set(shown.map((f) => f.id)))}
              >
                {allOpen ? "Collapse all" : "Expand all"}
              </Button>
            )}
            {canEdit && editing !== "new" && (
              <Button variant="primary" size="sm" prependIcon={<Plus />} onClick={() => setEditing("new")}>
                Question
              </Button>
            )}
          </div>
        </div>

        {/* the search, on narrow screens */}
        {searchBox("md:hidden", false)}

        {editing === "new" && (
          <FaqForm
            isNew
            topics={topics}
            initial={seed ?? { question: "", answer: "", topic: topic === ALL ? "" : topic }}
            onCancel={() => {
              setEditing(null);
              setSeed(null);
            }}
            onSave={save}
          />
        )}

        {shown.length ? (
          <ul className="flex flex-col gap-2">
            {shown.map((faq, index) => {
              const open = openIds.has(faq.id) || searching;
              if (editing === faq.id)
                return (
                  <li key={faq.id}>
                    <FaqForm initial={faq} topics={topics} onCancel={() => setEditing(null)} onSave={save} />
                  </li>
                );
              const row = item(index);
              return (
                <li
                  key={faq.id}
                  onDragOver={row.onDragOver}
                  onDrop={row.onDrop}
                  className={cn(
                    "group hover:shadow-sm rounded-xl border border-subtle bg-surface-1 transition-shadow",
                    open && "border-strong",
                    row.className
                  )}
                >
                  <div className="flex items-center gap-1 py-1 pr-2 pl-1">
                    {canEdit && !searching ? (
                      <span className="opacity-0 group-hover:opacity-100 focus-within:opacity-100">
                        <DragHandle {...handle(index, shown.length)} />
                      </span>
                    ) : (
                      <span className="w-2" />
                    )}
                    <button
                      type="button"
                      aria-expanded={open}
                      onClick={() => toggle(faq.id)}
                      className="flex min-w-0 flex-1 items-center gap-2 py-2 text-left"
                    >
                      <ChevronRight
                        className={cn(
                          "size-4 flex-shrink-0 text-tertiary transition-transform duration-150",
                          open && "rotate-90"
                        )}
                      />
                      <span className="min-w-0 flex-1 text-14 font-medium text-primary">
                        <Highlight text={faq.question} query={query} />
                      </span>
                      {(topic === ALL || searching) && faq.topic && (
                        <span className="hidden flex-shrink-0 rounded-full bg-layer-1 px-2 py-0.5 text-11 text-secondary sm:inline">
                          {faq.topic}
                        </span>
                      )}
                    </button>
                    <span className="flex items-center">
                      <IconButton label={copied === faq.id ? "Copied" : "Copy answer"} onClick={() => void copy(faq)}>
                        {copied === faq.id ? (
                          <Check className="size-3.5 text-success-primary" />
                        ) : (
                          <Copy className="size-3.5" />
                        )}
                      </IconButton>
                      {canEdit && (
                        <span className="flex opacity-0 group-hover:opacity-100 focus-within:opacity-100">
                          <IconButton label="Edit" onClick={() => setEditing(faq.id)}>
                            <Pencil className="size-3.5" />
                          </IconButton>
                          <IconButton label="Delete" danger onClick={() => setDeleting(faq)}>
                            <Trash2 className="size-3.5" />
                          </IconButton>
                        </span>
                      )}
                    </span>
                  </div>
                  {open && (
                    <div className="border-t border-subtle px-4 py-3 pl-12">
                      <p className="text-13 leading-relaxed whitespace-pre-wrap text-secondary">
                        <Highlight text={faq.answer} query={query} />
                      </p>
                      <div className="mt-3 flex items-center gap-3 text-11 text-tertiary">
                        {faq.use_count > 0 && <span>Used {faq.use_count}×</span>}
                        {faq.updated_at && <span>Updated {calculateTimeAgo(faq.updated_at)}</span>}
                      </div>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        ) : faqs.length ? (
          <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-subtle py-12 text-center">
            <Search className="size-5 text-tertiary" />
            <p className="text-13 text-secondary">No matches</p>
            <Button variant="ghost" size="sm" onClick={() => setQuery("")}>
              Clear search
            </Button>
          </div>
        ) : (
          editing !== "new" && (
            <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-subtle py-16 text-center">
              <span className="grid size-10 place-items-center rounded-full bg-layer-1">
                <MessageCircleQuestion className="size-5 text-secondary" />
              </span>
              <p className="text-14 font-medium text-primary">No questions yet</p>
              {canEdit && (
                <Button variant="primary" size="sm" prependIcon={<Plus />} onClick={() => setEditing("new")}>
                  Question
                </Button>
              )}
            </div>
          )
        )}
      </section>

      <AlertModalCore
        isOpen={!!deleting}
        handleClose={() => setDeleting(null)}
        handleSubmit={() => {
          if (deleting) remove(deleting.id);
          setDeleting(null);
        }}
        isSubmitting={false}
        title="Delete this question?"
        content={<>{deleting?.question}</>}
        primaryButtonText={{ loading: "Deleting", default: "Delete" }}
        secondaryButtonText="Cancel"
      />
    </div>
  );
});
