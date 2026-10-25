import { useState } from "react";
import useSWR from "swr";
import { BookMarked, Pencil, Plus, ShieldCheck, Trash2 } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Loader, ToggleSwitch } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { BRAND, GOLD_TEXT, rgb } from "@/components/branding/eaglelion";
import { GriffinIcon } from "@/components/ceo-assistant/griffin-icon";
// services
import type { TAssistantRule, TAssistantRuleInput } from "@/services/ceo-assistant.service";
import { ceoAssistantService } from "@/services/ceo-assistant.service";

const MAX_CONTENT = 4000;

/** Ready-made starting points, so the first rule isn't a blank page. */
const STARTERS: { title: string; content: string }[] = [
  {
    title: "Tone and format",
    content:
      "Address the executive directly and confidently. Lead with the verdict, keep each bullet to one line, and always end with the decisions you recommend.",
  },
  {
    title: "Company terms",
    content:
      'A "sprint" is a cycle in Eaglelion. Teamspaces are our engineering teams (Frontend, Backend, Infra, DBA, Scrum). Add the client and product names the company uses here.',
  },
  {
    title: "What matters most",
    content:
      "Flag anything overdue by more than 3 days, any person with more than 10 open work items, and any sprint below 60% done in its last week.",
  },
  {
    title: "Dates and money",
    content: "Use Addis Ababa time (UTC+3) and the Gregorian calendar. Show money in Ethiopian Birr (ETB).",
  },
];

const notifyError = (error: unknown, fallback: string) =>
  setToast({
    type: TOAST_TYPE.ERROR,
    title: "Not saved",
    message: (error as { error?: string } | undefined)?.error ?? fallback,
  });

function RuleForm(props: {
  /** an existing rule being edited */
  initial?: { title: string; content: string };
  /** a starter to fill a new rule with */
  prefill?: { title: string; content: string };
  submitLabel: string;
  onSubmit: (data: { title: string; content: string }) => Promise<boolean>;
  onCancel?: () => void;
}) {
  const { initial, prefill, submitLabel, onSubmit, onCancel } = props;
  const [title, setTitle] = useState(initial?.title ?? prefill?.title ?? "");
  const [content, setContent] = useState(initial?.content ?? prefill?.content ?? "");
  const [isSaving, setIsSaving] = useState(false);
  const canSave = title.trim() && content.trim() && content.length <= MAX_CONTENT && !isSaving;

  return (
    <form
      className="space-y-2.5"
      onSubmit={async (event) => {
        event.preventDefault();
        if (!canSave) return;
        setIsSaving(true);
        const saved = await onSubmit({ title: title.trim(), content: content.trim() });
        setIsSaving(false);
        if (saved && !initial) {
          setTitle("");
          setContent("");
        }
      }}
    >
      <input
        value={title}
        onChange={(event) => setTitle(event.target.value)}
        placeholder="Title, e.g. Company terms"
        maxLength={255}
        className="w-full rounded-lg border border-subtle bg-surface-1 px-3 py-2 text-13 font-medium text-primary outline-none placeholder:text-placeholder focus:border-[rgba(160,58,67,0.7)]"
      />
      <textarea
        value={content}
        onChange={(event) => setContent(event.target.value)}
        placeholder="What Griffin should know or do, in plain words…"
        rows={4}
        className="w-full resize-y rounded-lg border border-subtle bg-surface-1 px-3 py-2 text-13 leading-relaxed text-primary outline-none placeholder:text-placeholder focus:border-[rgba(160,58,67,0.7)]"
      />
      <div className="flex items-center justify-between gap-3">
        <span className={cn("text-11", content.length > MAX_CONTENT ? "text-danger-primary" : "text-tertiary")}>
          {content.length}/{MAX_CONTENT}
        </span>
        <div className="flex items-center gap-2">
          {onCancel && (
            <Button variant="secondary" type="button" onClick={onCancel}>
              Cancel
            </Button>
          )}
          <Button variant="primary" type="submit" disabled={!canSave} loading={isSaving}>
            {submitLabel}
          </Button>
        </div>
      </div>
    </form>
  );
}

/**
 * The knowledge base admins give Griffin: rules on how to act, company facts and terms. Every active rule goes into
 * Griffin's instructions for every answer; it still can only read the data.
 */
export function AssistantKnowledgeBase(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data: rules, mutate } = useSWR(`GRIFFIN_RULES_${workspaceSlug}`, () =>
    ceoAssistantService.listRules(workspaceSlug)
  );
  const [editingId, setEditingId] = useState<string | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState<string | null>(null);
  const [starter, setStarter] = useState<{ title: string; content: string } | null>(null);

  const createRule = async (data: TAssistantRuleInput) => {
    try {
      await ceoAssistantService.createRule(workspaceSlug, data);
      await mutate();
      setStarter(null);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Rule added", message: "Griffin follows it from the next answer." });
      return true;
    } catch (error) {
      notifyError(error, "The rule could not be added.");
      return false;
    }
  };

  const updateRule = async (rule: TAssistantRule, data: TAssistantRuleInput) => {
    try {
      await ceoAssistantService.updateRule(workspaceSlug, rule.id, data);
      await mutate();
      return true;
    } catch (error) {
      notifyError(error, "The rule could not be changed.");
      return false;
    }
  };

  const deleteRule = async (rule: TAssistantRule) => {
    try {
      await ceoAssistantService.deleteRule(workspaceSlug, rule.id);
      await mutate();
    } catch (error) {
      notifyError(error, "The rule could not be deleted.");
    } finally {
      setConfirmingDelete(null);
    }
  };

  if (!rules)
    return (
      <Loader className="space-y-3">
        <Loader.Item height="96px" />
        <Loader.Item height="160px" />
      </Loader>
    );

  const activeCount = rules.filter((rule) => rule.is_active).length;

  return (
    <div className="space-y-6">
      {/* what this is */}
      <div className="flex flex-col gap-4 rounded-xl border border-subtle bg-layer-1 p-4 sm:flex-row sm:items-center">
        <span
          className="grid h-12 w-12 flex-shrink-0 place-items-center rounded-xl text-white"
          style={{ background: `linear-gradient(135deg, ${rgb(BRAND.maroon)}, ${rgb(BRAND.wine)})` }}
        >
          <GriffinIcon className="h-7 w-7" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-14 font-semibold text-primary">Griffin reads these before every answer</p>
          <p className="mt-0.5 text-12 text-secondary">
            Write rules the way you'd brief a new chief of staff: how to answer, what to watch for, the words the
            company uses. Turn a rule off to pause it without losing it.
          </p>
        </div>
        <div className="flex flex-shrink-0 gap-2">
          <div className="rounded-lg border border-subtle bg-surface-1 px-3 py-2 text-center">
            <p className="text-18 leading-none font-bold text-primary tabular-nums">{activeCount}</p>
            <p className="mt-1 text-10 tracking-wide text-tertiary uppercase">active</p>
          </div>
          <div className="rounded-lg border border-subtle bg-surface-1 px-3 py-2 text-center">
            <p className="text-18 leading-none font-bold text-primary tabular-nums">{rules.length}</p>
            <p className="mt-1 text-10 tracking-wide text-tertiary uppercase">rules</p>
          </div>
        </div>
      </div>

      <p className="flex items-center gap-1.5 text-11 text-tertiary">
        <ShieldCheck className={cn("h-3.5 w-3.5", GOLD_TEXT)} />
        Rules shape how Griffin answers. They can never let it change data or reveal passwords and keys.
      </p>

      {/* add a rule */}
      <section className="space-y-3 rounded-xl border border-subtle bg-surface-1 p-4">
        <div className="flex items-center gap-2">
          <Plus className="h-4 w-4 text-secondary" />
          <h4 className="text-14 font-semibold text-primary">Add a rule</h4>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <span className="self-center text-11 text-tertiary">Start from:</span>
          {STARTERS.map((item) => (
            <button
              key={item.title}
              type="button"
              onClick={() => setStarter(item)}
              className={cn(
                "rounded-full border px-2.5 py-1 text-11 transition-colors",
                starter?.title === item.title
                  ? "border-[rgba(160,58,67,0.7)] bg-[rgba(160,58,67,0.12)] text-primary"
                  : "border-subtle text-secondary hover:text-primary"
              )}
            >
              {item.title}
            </button>
          ))}
        </div>
        <RuleForm
          key={starter?.title ?? "blank"}
          prefill={starter ?? undefined}
          submitLabel="Add rule"
          onSubmit={(data) => createRule({ ...data, is_active: true })}
        />
        {starter && <p className="text-11 text-tertiary">Adjust the starter to the company before adding it.</p>}
      </section>

      {/* the rules */}
      <section className="space-y-2.5">
        <div className="flex items-center gap-2">
          <BookMarked className="h-4 w-4 text-secondary" />
          <h4 className="text-14 font-semibold text-primary">Knowledge base</h4>
        </div>
        {rules.length === 0 ? (
          <p className="rounded-xl border border-dashed border-subtle px-4 py-8 text-center text-13 text-tertiary">
            No rules yet. Griffin answers with its general guidance until you add some.
          </p>
        ) : (
          rules.map((rule, index) => (
            <article
              key={rule.id}
              className={cn(
                "group rounded-xl border border-subtle bg-surface-1 p-4 transition-opacity",
                !rule.is_active && "opacity-60"
              )}
              style={{ boxShadow: rule.is_active ? `inset 3px 0 0 ${rgb(BRAND.maroon, 0.8)}` : undefined }}
            >
              {editingId === rule.id ? (
                <RuleForm
                  initial={{ title: rule.title, content: rule.content }}
                  submitLabel="Save"
                  onCancel={() => setEditingId(null)}
                  onSubmit={async (data) => {
                    const saved = await updateRule(rule, data);
                    if (saved) setEditingId(null);
                    return saved;
                  }}
                />
              ) : (
                <div className="flex items-start gap-3">
                  <span className="mt-0.5 w-5 flex-shrink-0 text-12 font-semibold text-tertiary tabular-nums">
                    {index + 1}.
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-13 font-semibold text-primary">{rule.title}</p>
                    <p className="mt-1 text-13 leading-relaxed whitespace-pre-wrap text-secondary">{rule.content}</p>
                  </div>
                  <div className="flex flex-shrink-0 items-center gap-1">
                    {confirmingDelete === rule.id ? (
                      <>
                        <Button variant="error-fill" size="sm" onClick={() => void deleteRule(rule)}>
                          Delete
                        </Button>
                        <Button variant="secondary" size="sm" onClick={() => setConfirmingDelete(null)}>
                          Keep
                        </Button>
                      </>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() => setEditingId(rule.id)}
                          className="rounded-md p-1.5 text-tertiary opacity-0 transition-opacity group-hover:opacity-100 hover:bg-layer-1 hover:text-primary focus:opacity-100"
                          aria-label={`Edit ${rule.title}`}
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmingDelete(rule.id)}
                          className="rounded-md p-1.5 text-tertiary opacity-0 transition-opacity group-hover:opacity-100 hover:bg-layer-1 hover:text-danger-primary focus:opacity-100"
                          aria-label={`Delete ${rule.title}`}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                        <span className="ml-1" title={rule.is_active ? "On: Griffin follows it" : "Off: paused"}>
                          <ToggleSwitch
                            value={rule.is_active}
                            onChange={(value) => void updateRule(rule, { is_active: value })}
                            size="md"
                          />
                        </span>
                      </>
                    )}
                  </div>
                </div>
              )}
            </article>
          ))
        )}
      </section>
    </div>
  );
}
