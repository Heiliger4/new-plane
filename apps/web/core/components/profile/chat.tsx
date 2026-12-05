import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { observer } from "mobx-react";
import useSWR, { useSWRConfig } from "swr";
import { Check, CheckCheck, Lock, MessageCircle, SendHorizontal, Trash2 } from "lucide-react";
// assets
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Avatar } from "@plane/ui";
import { cn, getFileURL, renderFormattedDate } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser } from "@/hooks/store/user";
// services
import type { TDirectMessage } from "@/services/direct-message.service";
import { directMessageService } from "@/services/direct-message.service";
// local imports
import { conversationsKey } from "./chat-sidebar";

const errorText = (error: unknown) => {
  const data = (error ?? {}) as { error?: string; body?: string[] };
  return data.error ?? data.body?.[0] ?? "Try again.";
};

/**
 * Clear glass, like a glass tile: almost no blur (the photo stays sharp behind it), a thick rim that catches light on
 * its top-left and bottom-right edges, inner shading for depth, and a soft shadow so it floats.
 */
const GLASS_STYLES = `
.dm-glass {
  position: relative;
  isolation: isolate;
  color: #fff;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.45);
  border-radius: 22px;
  -webkit-backdrop-filter: blur(1.5px) saturate(1.35) brightness(1.08);
  backdrop-filter: blur(1.5px) saturate(1.35) brightness(1.08);
  box-shadow:
    0 10px 28px rgba(0, 0, 0, 0.28),
    0 2px 6px rgba(0, 0, 0, 0.18),
    inset 0 0 0 1px rgba(255, 255, 255, 0.35),
    inset 3px 4px 3px -2px rgba(255, 255, 255, 0.75),
    inset -3px -4px 4px -2px rgba(255, 255, 255, 0.45),
    inset 0 -10px 18px -10px rgba(255, 255, 255, 0.35),
    inset 0 12px 20px -14px rgba(0, 0, 0, 0.25);
}
/* the lit rim: bright where the light hits, fading along the sides */
.dm-glass::before {
  content: "";
  position: absolute;
  inset: 0;
  border-radius: inherit;
  padding: 1.5px;
  background: linear-gradient(
    135deg,
    rgba(255, 255, 255, 0.95) 0%,
    rgba(255, 255, 255, 0.25) 22%,
    rgba(255, 255, 255, 0.05) 50%,
    rgba(255, 255, 255, 0.3) 78%,
    rgba(255, 255, 255, 0.8) 100%
  );
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask-composite: xor;
  mask: linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0);
  pointer-events: none;
  z-index: -1;
}
/* a soft sheen across the top, as light bends through the thick edge */
.dm-glass::after {
  content: "";
  position: absolute;
  inset: 2px 10% auto 10%;
  height: 40%;
  border-radius: inherit;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.22), rgba(255, 255, 255, 0));
  pointer-events: none;
  z-index: -1;
}
.dm-glass-mine { background: rgba(255, 255, 255, 0.16); }
.dm-glass-theirs { background: rgba(255, 255, 255, 0.07); }
`;

const timeOf = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

/** A private chat with this person: only the two of you see it. */
export const ProfileChat = observer(function ProfileChat(props: { workspaceSlug: string; userId: string }) {
  const { workspaceSlug, userId } = props;
  const { mutate: globalMutate } = useSWRConfig();
  const { data: currentUser } = useUser();
  const { getUserDetails } = useMember();
  const person = getUserDetails(userId);
  const name = [person?.first_name, person?.last_name].filter(Boolean).join(" ") || person?.display_name || "Chat";
  const avatarUrl = person?.avatar_url ? getFileURL(person.avatar_url) : undefined;
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const { data: messages, mutate } = useSWR(
    `DIRECT_MESSAGES_${workspaceSlug}_${userId}`,
    () => directMessageService.list(workspaceSlug, userId),
    { refreshInterval: 5000, revalidateOnFocus: true }
  );

  // opening the chat reads their messages: the history's unread count follows
  const count = messages?.length;
  useEffect(() => {
    if (count !== undefined) void globalMutate(conversationsKey(workspaceSlug));
  }, [count, globalMutate, workspaceSlug]);

  // the box grows with what is typed, up to a few lines, then scrolls
  useEffect(() => {
    const element = inputRef.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, 160)}px`;
  }, [text]);

  // keep the newest message in view
  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [count]);

  const send = async () => {
    const body = text.trim();
    if (!body || sending) return;
    setSending(true);
    try {
      const message = await directMessageService.send(workspaceSlug, userId, body);
      setText("");
      await mutate((current) => [...(current ?? []), message], { revalidate: false });
      void globalMutate(conversationsKey(workspaceSlug));
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not sent", message: errorText(error) });
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  };

  const remove = async (messageId: string) => {
    try {
      await directMessageService.remove(workspaceSlug, userId, messageId);
      await mutate((current) => (current ?? []).filter((m) => m.id !== messageId), { revalidate: false });
      void globalMutate(conversationsKey(workspaceSlug));
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not deleted", message: errorText(error) });
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send();
    }
  };

  const list = messages ?? [];
  // a new day gets a date chip; messages from the same person in a row sit closer together
  const rows = list.map((message, index) => {
    const previous: TDirectMessage | undefined = list[index - 1];
    const next: TDirectMessage | undefined = list[index + 1];
    const day = new Date(message.created_at).toDateString();
    return {
      message,
      mine: message.sender_id === currentUser?.id,
      newDay: !previous || new Date(previous.created_at).toDateString() !== day,
      first: !previous || previous.sender_id !== message.sender_id,
      last: !next || next.sender_id !== message.sender_id,
    };
  });

  return (
    <section
      className="shadow-xl relative flex h-full min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-white/10 bg-[#0d0a0b]"
      aria-label={`Chat with ${name}`}
    >
      <style>{GLASS_STYLES}</style>
      {/* the board: near black with soft glows of the brand crimson, the same in light and dark mode */}
      <div
        aria-hidden
        className="absolute inset-0"
        style={{
          background: [
            "radial-gradient(60% 50% at 0% 0%, oklch(0.42 0.13 18 / 0.55), transparent 70%)",
            "radial-gradient(55% 45% at 100% 100%, oklch(0.34 0.09 18 / 0.6), transparent 70%)",
            "radial-gradient(40% 35% at 85% 15%, oklch(0.30 0.05 18 / 0.35), transparent 70%)",
            "#0d0a0b",
          ].join(", "),
        }}
      />
      <header className="relative z-10 flex items-center gap-3 border-b border-white/10 bg-black/35 px-5 py-3 backdrop-blur-md">
        <span className="rounded-full ring-2 ring-white/25">
          <Avatar name={name} src={avatarUrl} size="lg" />
        </span>
        <span className="text-15 min-w-0 flex-1 truncate font-semibold text-white">{name}</span>
        <span className="grid h-7 w-7 place-items-center rounded-full bg-white/10 text-white/80" title="Private">
          <Lock className="h-3.5 w-3.5" aria-label="Private" />
        </span>
      </header>

      <div ref={listRef} className="relative z-10 flex min-h-0 flex-1 flex-col overflow-y-auto px-6 py-5">
        {rows.length === 0 && (
          <span className="m-auto grid h-16 w-16 place-items-center rounded-full bg-white/10 text-white/80 backdrop-blur-md">
            <MessageCircle className="h-7 w-7" />
          </span>
        )}
        {rows.map(({ message, mine, newDay, first, last }) => (
          <div key={message.id} className={cn("flex flex-col", first ? "mt-3" : "mt-1")}>
            {newDay && (
              <span className="my-3 self-center rounded-full bg-black/45 px-3 py-1 text-11 text-white/80 backdrop-blur-md">
                {renderFormattedDate(message.created_at)}
              </span>
            )}
            <div className={cn("group flex items-end gap-1.5", mine ? "flex-row-reverse" : "flex-row")}>
              <div
                title={timeOf(message.created_at)}
                className={cn(
                  // clear glass with a thick lit rim: yours a little brighter, theirs a little smoked
                  "dm-glass max-w-[68%] min-w-0 px-4 py-2 text-13 leading-relaxed [overflow-wrap:anywhere] whitespace-pre-wrap",
                  mine ? "dm-glass-mine" : "dm-glass-theirs"
                )}
              >
                {message.body}
              </div>
              {mine && (
                <button
                  type="button"
                  aria-label="Delete"
                  onClick={() => void remove(message.id)}
                  className="invisible mb-1.5 grid h-6 w-6 place-items-center rounded-full bg-black/40 text-white/70 group-hover:visible hover:text-[#FF8A8A]"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              )}
            </div>
            {last && (
              <span
                className={cn(
                  "mt-1 flex items-center gap-1 text-10 text-white/65",
                  mine ? "self-end pr-1" : "self-start pl-1"
                )}
              >
                {timeOf(message.created_at)}
                {mine &&
                  (message.read_at ? (
                    <CheckCheck className="h-3 w-3 text-white" aria-label="Seen" />
                  ) : (
                    <Check className="h-3 w-3" aria-label="Sent" />
                  ))}
              </span>
            )}
          </div>
        ))}
      </div>

      <div className="relative z-10 border-t border-white/10 bg-black/35 p-4 backdrop-blur-md">
        <div className="dm-glass dm-glass-theirs flex items-end gap-2 rounded-[22px] py-1.5 pr-1.5 pl-4">
          <textarea
            ref={inputRef}
            value={text}
            rows={1}
            maxLength={5000}
            placeholder="Message"
            aria-label="Message"
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKeyDown}
            className="block flex-1 resize-none overflow-y-auto bg-transparent py-1.5 text-13 leading-5 text-white outline-none placeholder:text-white/50"
          />
          <button
            type="button"
            aria-label="Send"
            disabled={!text.trim() || sending}
            onClick={() => void send()}
            className="dm-glass dm-glass-mine grid h-9 w-9 flex-shrink-0 place-items-center rounded-full transition-opacity disabled:opacity-35"
          >
            <SendHorizontal className="h-4 w-4" />
          </button>
        </div>
      </div>
    </section>
  );
});
