import { useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { observer } from "mobx-react";
import ReactMarkdown from "react-markdown";
import type { Components } from "react-markdown";
import { ArrowUp, History, Lock, ShieldCheck, Square, SquarePen } from "lucide-react";
// plane imports
import { Avatar } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// assets
import eagleArt from "@/app/assets/branding/eaglelion-eagle.webp?url";
import lionArt from "@/app/assets/branding/eaglelion-lion.webp?url";
// components
import { BRAND, rgb } from "@/components/branding/eaglelion";
import { AnswerChart } from "@/components/ceo-assistant/answer-chart";
import { GriffinIcon } from "@/components/ceo-assistant/griffin-icon";
import { AssistantHistory } from "@/components/ceo-assistant/history";
import { ReadAloudControls, useReadAloud } from "@/components/ceo-assistant/read-aloud";
import { VoiceQuestionButton, useVoiceQuestion } from "@/components/ceo-assistant/voice-question";
import { ASSISTANT_PERMISSION, useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
// hooks
import { useUser } from "@/hooks/store/user";
// services
import { ceoAssistantService } from "@/services/ceo-assistant.service";
import type { TAssistantStreamEvent } from "@/services/ceo-assistant.service";

/**
 * `stopped`: the question whose answer was stopped (it isn't saved, so it's gone after a reload).
 * `streaming`: the answer Griffin is still writing.
 */
type TMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  failed?: boolean;
  stopped?: boolean;
  streaming?: boolean;
};

/** How many of the suggestions a phone shows (they fill its screen otherwise). */
const PHONE_SUGGESTIONS = 3;
const SUGGESTIONS = [
  "How are our projects doing this month?",
  "Who has the most overdue work right now?",
  "Which teamspace finished the most work in the last 30 days?",
  "Summarize this month's KPI leaders by teamspace.",
  "What's blocked, and who is it waiting on?",
  "How many work items did we finish each week this quarter?",
];

/** Which conversation was open last, so a reload comes back to it (a convenience; the conversations live on the server). */
const lastOpenKey = (workspaceSlug: string, userId: string) => `griffin:last:${workspaceSlug}:${userId}`;

const readLastOpen = (key: string) => {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
};

const writeLastOpen = (key: string, id: string | null) => {
  try {
    if (id) window.localStorage.setItem(key, id);
    else window.localStorage.removeItem(key);
  } catch {
    // storage unavailable: nothing to remember
  }
};

/** Whether the screen is phone-sized (below Tailwind's `sm`), for what can't be switched with a class. */
function useIsNarrow() {
  const [isNarrow, setIsNarrow] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(max-width: 639px)");
    const update = () => setIsNarrow(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return isNarrow;
}

/** Griffin's avatar: its mark on a maroon disc. */
function GriffinAvatar(props: { className?: string }) {
  return (
    <span
      className={cn("grid flex-shrink-0 place-items-center rounded-full text-white", props.className ?? "h-8 w-8")}
      style={{ background: `linear-gradient(135deg, ${rgb(BRAND.maroon)}, ${rgb(BRAND.wine)})` }}
    >
      <GriffinIcon className="h-[60%] w-[60%]" />
    </span>
  );
}

const newId = () => Math.random().toString(36).slice(2);

/** Answers are Markdown; a ```chart block becomes a chart. */
const MARKDOWN_COMPONENTS: Components = {
  pre: ({ children }) => <>{children}</>,
  // a ```chart block (only fenced blocks carry a language class) is drawn as a chart
  code: ({ className, children }) =>
    className?.includes("language-chart") ? (
      <AnswerChart source={String(children)} />
    ) : (
      <code className="rounded-sm bg-layer-2 px-1 py-px font-code text-12">{children}</code>
    ),
};

const KEYFRAMES = `
@keyframes ceo-breathe { 0%,100% { transform: scale(1); } 50% { transform: scale(1.03); } }
@keyframes ceo-orbit { to { transform: rotate(360deg); } }
@keyframes ceo-glow { 0%,100% { opacity: .35; } 50% { opacity: 1; } }
@keyframes ceo-shimmer { from { background-position: -200% 0; } to { background-position: 200% 0; } }
@keyframes ceo-fade { 0% { opacity: 0; transform: translateY(4px); } 15%,85% { opacity: 1; transform: none; } 100% { opacity: 0; transform: translateY(-4px); } }
`;

const THINKING_STEPS = [
  "Reading the projects…",
  "Checking sprints and deadlines…",
  "Looking at who is working on what…",
  "Crunching the numbers…",
  "Cross-checking the results…",
  "Putting the answer together…",
];

/** While the answer is being prepared: the eagle in a turning gold-and-maroon ring, and what it's doing. */
function Thinking() {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setStep((index) => (index + 1) % THINKING_STEPS.length), 2200);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="flex gap-3">
      <span className="relative grid h-8 w-8 flex-shrink-0 place-items-center">
        <span
          className="absolute -inset-1 rounded-full"
          style={{
            background: `conic-gradient(from 0deg, ${rgb(BRAND.maroon)}, rgb(var(--desk-gold)), transparent 60%, ${rgb(BRAND.maroon)})`,
            animation: "ceo-orbit 1.4s linear infinite",
          }}
        />
        <span
          className="relative rounded-full bg-[var(--desk-bg)] p-[2px]"
          style={{ animation: "ceo-glow 1.6s ease-in-out infinite" }}
        >
          <GriffinAvatar className="h-7 w-7" />
        </span>
      </span>
      <div className="min-w-0 flex-1 rounded-2xl rounded-tl-sm border border-subtle bg-surface-1/70 px-4 py-3">
        <p
          key={step}
          className="text-13 font-medium"
          style={{ color: "rgb(var(--desk-sand))", animation: "ceo-fade 2.2s ease-in-out both" }}
        >
          {THINKING_STEPS[step]}
        </p>
        <div className="mt-3 space-y-2">
          {[92, 76, 54].map((width) => (
            <span
              key={width}
              className="block h-2.5 rounded-full"
              style={{
                width: `${width}%`,
                background: `linear-gradient(90deg, ${rgb(BRAND.maroon, 0.06)}, ${rgb(BRAND.maroon, 0.35)}, ${rgb(BRAND.maroon, 0.06)})`,
                backgroundSize: "200% 100%",
                animation: "ceo-shimmer 1.8s linear infinite",
              }}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

/**
 * Griffin, the C-Suite's AI assistant: conversations about the company's data, saved on the server for the C-Suite only,
 * with the past ones listed on the left. It can only read.
 */
export const CEOAssistantRoot = observer(function CEOAssistantRoot(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data: user } = useUser();
  const { isLoaded, hasPermission } = useFeaturePermissions(workspaceSlug);
  const [messages, setMessages] = useState<TMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [isHistoryOpen, setIsHistoryOpen] = useState(() => typeof window === "undefined" || window.innerWidth >= 1024);
  const [isOpening, setIsOpening] = useState(false);
  const [draft, setDraft] = useState("");
  const [isThinking, setIsThinking] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  // the question being answered, so Stop can give it up
  const pendingRef = useRef<{ requestId: string; controller: AbortController } | null>(null);
  const readAloud = useReadAloud(workspaceSlug);
  const isNarrow = useIsNarrow();
  // `send` comes after the early returns below, so the microphone reaches it through this ref
  const sendRef = useRef<((text: string) => Promise<void>) | null>(null);
  // a spoken question is asked as soon as it's written down (after anything already typed in the box)
  const voice = useVoiceQuestion(workspaceSlug, (text) => {
    void sendRef.current?.(draft.trim() ? `${draft.trim()} ${text}` : text);
  });
  const canUse = isLoaded && hasPermission(ASSISTANT_PERMISSION);
  const lastKey = user?.id ? lastOpenKey(workspaceSlug, user.id) : null;

  const { data: conversations, mutate: refreshConversations } = useSWR(
    canUse ? `GRIFFIN_CONVERSATIONS_${workspaceSlug}` : null,
    () => ceoAssistantService.listConversations(workspaceSlug),
    { revalidateOnFocus: false }
  );

  const openConversation = async (id: string) => {
    if (id === conversationId || isThinking) return;
    setIsOpening(true);
    readAloud.stop();
    try {
      const conversation = await ceoAssistantService.getConversation(workspaceSlug, id);
      setConversationId(conversation.id);
      setMessages(conversation.messages.map(({ id: messageId, role, text }) => ({ id: messageId, role, text })));
      if (lastKey) writeLastOpen(lastKey, conversation.id);
    } catch {
      // gone (deleted elsewhere): forget it
      if (lastKey) writeLastOpen(lastKey, null);
      void refreshConversations();
    } finally {
      setIsOpening(false);
      if (window.innerWidth < 1024) setIsHistoryOpen(false);
    }
  };

  const startNew = () => {
    if (isThinking) return;
    readAloud.stop();
    setConversationId(null);
    setMessages([]);
    if (lastKey) writeLastOpen(lastKey, null);
    if (window.innerWidth < 1024) setIsHistoryOpen(false);
    inputRef.current?.focus();
  };

  const renameConversation = async (id: string, title: string) => {
    if (!title.trim()) return;
    await ceoAssistantService.renameConversation(workspaceSlug, id, title.trim());
    await refreshConversations();
  };

  const deleteConversation = async (id: string) => {
    await ceoAssistantService.deleteConversation(workspaceSlug, id);
    if (id === conversationId) startNew();
    await refreshConversations();
  };

  // come back to the conversation that was open last
  useEffect(() => {
    if (!canUse || !lastKey) return;
    const lastId = readLastOpen(lastKey);
    if (lastId) void openConversation(lastId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canUse, lastKey]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, isThinking]);

  if (!isLoaded) return null;
  if (!hasPermission(ASSISTANT_PERMISSION))
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center">
        <Lock className="h-6 w-6 text-tertiary" />
        <p className="text-16 font-medium text-primary">Griffin is only for the C-Suite</p>
      </div>
    );

  const send = async (text: string) => {
    const question = text.trim();
    if (!question || isThinking) return;
    const questionId = newId();
    setMessages((prev) => [...prev, { id: questionId, role: "user", text: question }]);
    setDraft("");
    setIsThinking(true);
    const pending = { requestId: `${newId()}${newId()}`, controller: new AbortController() };
    pendingRef.current = pending;
    // the answer appears in its own bubble as soon as Griffin starts writing it
    const answerId = newId();
    const dropAnswer = () => setMessages((prev) => prev.filter((message) => message.id !== answerId));
    const markStopped = () => {
      dropAnswer();
      setMessages((prev) =>
        prev.map((message) => (message.id === questionId ? { ...message, stopped: true } : message))
      );
    };
    const onEvent = (event: TAssistantStreamEvent) => {
      if (event.type === "reset") dropAnswer();
      if (event.type !== "delta") return;
      setMessages((prev) =>
        prev.some((message) => message.id === answerId)
          ? prev.map((message) => (message.id === answerId ? { ...message, text: message.text + event.text } : message))
          : [...prev, { id: answerId, role: "assistant", text: event.text, streaming: true }]
      );
    };
    try {
      const answer = await ceoAssistantService.askStream(workspaceSlug, question, conversationId, {
        requestId: pending.requestId,
        signal: pending.controller.signal,
        onEvent,
      });
      if (answer.stopped) {
        markStopped();
        return;
      }
      const reply = answer.reply;
      setMessages((prev) => [
        ...prev.filter((message) => message.id !== answerId),
        { id: answerId, role: "assistant", text: reply },
      ]);
      setConversationId(answer.conversation.id);
      if (lastKey) writeLastOpen(lastKey, answer.conversation.id);
      void refreshConversations();
    } catch (error) {
      if (pending.controller.signal.aborted) {
        markStopped();
        return;
      }
      const message = (error as { error?: string } | undefined)?.error ?? "Something went wrong. Try again.";
      setMessages((prev) => [
        ...prev.filter((item) => item.id !== answerId),
        { id: newId(), role: "assistant", text: message, failed: true },
      ]);
    } finally {
      pendingRef.current = null;
      setIsThinking(false);
      inputRef.current?.focus();
    }
  };

  sendRef.current = send;

  /** Stop, like in other chat apps: stop waiting now, and tell the server to give up and not save the answer. */
  const stop = () => {
    const pending = pendingRef.current;
    if (!pending) return;
    pending.controller.abort();
    ceoAssistantService.stop(workspaceSlug, pending.requestId).catch(() => {
      // the answer may still be saved; nothing else to do
    });
  };

  const firstName = user?.first_name || user?.display_name || "";
  const isEmpty = messages.length === 0;
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";

  return (
    <div className="relative isolate flex h-full flex-col overflow-hidden bg-[var(--desk-bg)] [--desk-bg:#fbf6f4] [--desk-gold:150,110,20] [--desk-sand:146,84,40] dark:[--desk-bg:#0b0708] dark:[--desk-gold:201,162,39] dark:[--desk-sand:226,190,120]">
      <style>{KEYFRAMES}</style>
      {/* the eagle and the lion, watching over the desk */}
      <img
        src={eagleArt}
        alt=""
        aria-hidden
        className="pointer-events-none absolute top-0 -left-24 -z-10 h-[85%] w-auto [mask-image:linear-gradient(to_right,black_30%,transparent_85%)] opacity-[0.13] mix-blend-multiply [filter:invert(1)_hue-rotate(180deg)] select-none md:-left-10 dark:opacity-[0.22] dark:mix-blend-normal dark:[filter:none]"
        style={{ animation: "ceo-breathe 9s ease-in-out infinite" }}
      />
      <img
        src={lionArt}
        alt=""
        aria-hidden
        className="pointer-events-none absolute top-0 -right-24 -z-10 h-[85%] w-auto [mask-image:linear-gradient(to_left,black_30%,transparent_85%)] opacity-[0.13] mix-blend-multiply [filter:invert(1)_hue-rotate(180deg)] select-none md:-right-10 dark:opacity-[0.22] dark:mix-blend-normal dark:[filter:none]"
        style={{ animation: "ceo-breathe 9s 4.5s ease-in-out infinite" }}
      />
      <div
        className="pointer-events-none absolute inset-0 -z-10"
        style={{
          background: `radial-gradient(ellipse 70% 55% at 50% 0%, ${rgb(BRAND.maroon, 0.28)}, transparent 70%), linear-gradient(to bottom, transparent 55%, var(--desk-bg))`,
        }}
      />

      {/* the desk's title bar */}
      <div className="flex items-center justify-between gap-3 border-b border-subtle px-3 py-3 md:px-6">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setIsHistoryOpen((open) => !open)}
            className="rounded-md p-1.5 text-tertiary transition-colors hover:bg-layer-1 hover:text-primary"
            aria-label={isHistoryOpen ? "Hide conversations" : "Show conversations"}
            title={isHistoryOpen ? "Hide conversations" : "Show conversations"}
          >
            <History className="h-4 w-4" />
          </button>
          <GriffinAvatar className="h-8 w-8 ring-2 ring-[rgba(201,162,39,0.35)]" />
          <div className="leading-tight">
            <p className="text-14 font-semibold tracking-wide text-primary">Griffin</p>
            <p className="hidden text-11 text-tertiary sm:block">
              Eaglelion&apos;s intelligence · the C-Suite&apos;s private desk
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {!isEmpty && (
            <button
              type="button"
              onClick={startNew}
              className="flex items-center gap-1.5 rounded-full border border-subtle bg-surface-1/70 px-2.5 py-1 text-11 text-secondary transition-colors hover:text-primary"
            >
              <SquarePen className="h-3 w-3" /> New
            </button>
          )}
          <span
            className="flex items-center gap-1.5 rounded-full border border-subtle bg-surface-1/70 px-2.5 py-1 text-11 text-secondary"
            title="Read-only · only you"
          >
            <ShieldCheck className="h-3 w-3" style={{ color: "rgb(var(--desk-gold))" }} />
            <span className="hidden sm:inline">Read-only · only you</span>
          </span>
        </div>
      </div>

      <div className="relative flex min-h-0 flex-1">
        {isHistoryOpen && (
          <>
            <button
              type="button"
              aria-label="Hide conversations"
              className="absolute inset-0 z-10 bg-black/30 lg:hidden"
              onClick={() => setIsHistoryOpen(false)}
            />
            <aside className="absolute inset-y-0 left-0 z-20 w-64 flex-shrink-0 border-r border-subtle bg-[var(--desk-bg)]/95 backdrop-blur lg:static lg:bg-surface-1/40">
              <AssistantHistory
                conversations={conversations}
                activeId={conversationId}
                onOpen={(id) => void openConversation(id)}
                onNew={startNew}
                onRename={renameConversation}
                onDelete={deleteConversation}
              />
            </aside>
          </>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          <div className={cn("flex-1 overflow-y-auto px-4 pt-6 pb-4 md:px-8", isOpening && "opacity-60")}>
            <div className="mx-auto w-full max-w-3xl">
              {isEmpty ? (
                <div className="flex flex-col items-center pt-4 text-center sm:pt-8 md:pt-14">
                  <p
                    className="text-11 font-semibold tracking-[0.3em] uppercase"
                    style={{ color: "rgb(var(--desk-gold))" }}
                  >
                    {greeting}
                  </p>
                  <h1 className="font-black mt-3 text-[1.6rem] leading-tight tracking-tight text-primary sm:text-[2rem] md:text-[2.75rem]">
                    {firstName ? `${firstName}, what do you want to know?` : "What do you want to know?"}
                  </h1>
                  <p className="mt-3 hidden max-w-lg text-14 text-secondary sm:block">
                    Ask about projects, people, sprints and KPIs. I read the company&apos;s data directly, show you
                    what&apos;s at risk and what to decide, and never change a thing.
                  </p>
                  <div className="mt-6 grid w-full grid-cols-1 gap-2.5 sm:mt-10 sm:grid-cols-2">
                    {SUGGESTIONS.map((suggestion, index) => (
                      <button
                        key={suggestion}
                        type="button"
                        onClick={() => void send(suggestion)}
                        className={cn(
                          "group flex items-center justify-between gap-3 rounded-xl border border-subtle bg-surface-1/70 px-4 py-3 text-left text-13 text-secondary backdrop-blur transition-all hover:border-[rgba(160,58,67,0.7)] hover:bg-[rgba(160,58,67,0.12)] hover:text-primary",
                          // a phone shows the first three
                          index >= PHONE_SUGGESTIONS && "hidden sm:flex"
                        )}
                      >
                        {suggestion}
                        <ArrowUp className="h-3.5 w-3.5 rotate-45 opacity-0 transition-opacity group-hover:opacity-100" />
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="space-y-7">
                  {messages.map((message) =>
                    message.role === "user" ? (
                      <div key={message.id} className="flex justify-end gap-3">
                        <div className="flex max-w-[80%] flex-col items-end gap-1">
                          <div
                            className="rounded-2xl rounded-tr-sm px-4 py-2.5 text-14 whitespace-pre-wrap text-white shadow-raised-200"
                            style={{ background: `linear-gradient(135deg, ${rgb(BRAND.maroon)}, ${rgb(BRAND.wine)})` }}
                          >
                            {message.text}
                          </div>
                          {message.stopped && <p className="text-11 text-tertiary">You stopped this answer.</p>}
                        </div>
                        <Avatar src={getFileURL(user?.avatar_url ?? "")} name={user?.display_name} size="md" />
                      </div>
                    ) : (
                      <div key={message.id} className="flex gap-3">
                        <GriffinAvatar />
                        <div
                          className={cn(
                            "min-w-0 flex-1 rounded-2xl rounded-tl-sm border bg-surface-1/70 px-4 py-3 backdrop-blur",
                            message.failed ? "border-[rgba(239,68,68,0.4)]" : "border-subtle"
                          )}
                        >
                          <div
                            className={cn(
                              "max-w-none text-14 leading-relaxed text-primary [&_h3]:mt-4 [&_h3]:mb-1 [&_h3]:text-16 [&_h3]:font-semibold [&_h4]:mt-3 [&_h4]:font-semibold [&_li]:my-0.5 [&_ol]:list-decimal [&_ol]:pl-5 [&_p]:my-1.5 [&_strong]:font-semibold [&_strong]:text-primary [&_ul]:list-disc [&_ul]:pl-5",
                              message.failed && "text-danger-primary"
                            )}
                          >
                            <ReactMarkdown components={MARKDOWN_COMPONENTS}>{message.text}</ReactMarkdown>
                          </div>
                          {!message.failed && !message.streaming && (
                            <ReadAloudControls readAloud={readAloud} messageId={message.id} text={message.text} />
                          )}
                        </div>
                      </div>
                    )
                  )}
                  {isThinking && !messages.some((message) => message.streaming) && <Thinking />}
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          </div>

          <div className="px-4 pt-2 pb-4 md:px-8">
            <div className="mx-auto w-full max-w-3xl">
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  void send(draft);
                }}
                className="flex items-end gap-2 rounded-2xl border border-subtle bg-surface-1/90 p-2 shadow-raised-200 backdrop-blur transition-colors focus-within:border-[rgba(160,58,67,0.8)]"
              >
                <textarea
                  ref={inputRef}
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      void send(draft);
                    }
                  }}
                  rows={1}
                  placeholder={isNarrow ? "Ask Griffin…" : "Ask about projects, people, sprints, KPIs…"}
                  className="max-h-40 min-h-9 flex-1 resize-none bg-transparent px-2 py-2 text-14 text-primary outline-none placeholder:text-placeholder"
                />
                <VoiceQuestionButton
                  voice={{
                    ...voice,
                    // Griffin stops talking while you speak
                    start: () => {
                      readAloud.stop();
                      voice.start();
                    },
                  }}
                  disabled={isThinking}
                />
                {isThinking ? (
                  <button
                    type="button"
                    onClick={stop}
                    className="grid h-9 w-9 flex-shrink-0 place-items-center rounded-xl text-white"
                    style={{ background: `linear-gradient(135deg, ${rgb(BRAND.maroon)}, ${rgb(BRAND.rust)})` }}
                    aria-label="Stop"
                    title="Stop"
                  >
                    <Square className="h-3.5 w-3.5 fill-current" />
                  </button>
                ) : (
                  <button
                    type="submit"
                    disabled={!draft.trim()}
                    className="grid h-9 w-9 flex-shrink-0 place-items-center rounded-xl text-white transition-opacity disabled:opacity-35"
                    style={{ background: `linear-gradient(135deg, ${rgb(BRAND.maroon)}, ${rgb(BRAND.rust)})` }}
                    aria-label="Ask"
                  >
                    <ArrowUp className="h-4 w-4" />
                  </button>
                )}
              </form>
              {voice.error ? (
                <p className="mt-2 text-11 text-danger-primary">{voice.error}</p>
              ) : (
                <p className="mt-2 hidden text-11 text-tertiary sm:block">
                  Answers come from live company data. Conversations are saved for you only. Tap the microphone to ask
                  in Amharic or English.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
});
