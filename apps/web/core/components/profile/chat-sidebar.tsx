import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Search } from "lucide-react";
// plane imports
import { Avatar } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser } from "@/hooks/store/user";
// services
import { directMessageService } from "@/services/direct-message.service";

export const conversationsKey = (workspaceSlug: string) => `DIRECT_MESSAGE_CONVERSATIONS_${workspaceSlug}`;

/** "14:32" today, "Mon" this week, else "12 Nov". */
const shortTime = (iso: string) => {
  const date = new Date(iso);
  const now = new Date();
  if (date.toDateString() === now.toDateString())
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  if (now.getTime() - date.getTime() < 6 * 24 * 3600 * 1000) return date.toLocaleDateString([], { weekday: "short" });
  return date.toLocaleDateString([], { day: "numeric", month: "short" });
};

/** The chat history: everyone you've talked to, newest first; search finds anyone in the workspace. */
export const ChatSidebar = observer(function ChatSidebar(props: { workspaceSlug: string; activeUserId: string }) {
  const { workspaceSlug, activeUserId } = props;
  const [search, setSearch] = useState("");
  const { data: currentUser } = useUser();
  const {
    getUserDetails,
    workspace: { getWorkspaceMemberIds },
  } = useMember();
  const { data: conversations } = useSWR(
    conversationsKey(workspaceSlug),
    () => directMessageService.conversations(workspaceSlug),
    { refreshInterval: 10000, revalidateOnFocus: true }
  );

  const term = search.trim().toLowerCase();
  const nameOf = (userId: string) => {
    const user = getUserDetails(userId);
    return [user?.first_name, user?.last_name].filter(Boolean).join(" ") || user?.display_name || "Someone";
  };
  const matches = (userId: string) => {
    const user = getUserDetails(userId);
    return (
      !term || [user?.display_name, user?.first_name, user?.last_name].some((p) => p?.toLowerCase().includes(term))
    );
  };

  const history = (conversations ?? []).filter((c) => matches(c.user_id));
  // while searching: people you haven't talked to yet
  const talked = new Set((conversations ?? []).map((c) => c.user_id));
  const others = term
    ? getWorkspaceMemberIds(workspaceSlug)
        .filter((id) => id !== currentUser?.id && !talked.has(id) && matches(id))
        .slice(0, 12)
    : [];

  const row = (userId: string, children: React.ReactNode, unread = 0) => {
    const user = getUserDetails(userId);
    const active = userId === activeUserId;
    return (
      <Link
        key={userId}
        href={`/${workspaceSlug}/profile/${userId}/chat`}
        className={cn(
          "flex items-center gap-3 rounded-xl px-3 py-2.5 transition-colors",
          active ? "bg-accent-subtle" : "hover:bg-layer-1"
        )}
      >
        <span className="relative flex-shrink-0">
          <Avatar name={nameOf(userId)} src={getFileURL(user?.avatar_url ?? "")} size="lg" />
          {unread > 0 && (
            <span className="absolute -top-0.5 -right-0.5 h-2.5 w-2.5 rounded-full bg-accent-primary ring-2 ring-[var(--background-color-surface-1)]" />
          )}
        </span>
        <span className="min-w-0 flex-1">{children}</span>
      </Link>
    );
  };

  return (
    <aside className="flex h-full w-72 flex-shrink-0 flex-col overflow-hidden rounded-2xl border border-subtle bg-surface-1">
      <div className="border-b border-subtle p-3">
        <div className="flex items-center gap-2 rounded-xl bg-layer-1 px-3 py-2">
          <Search className="h-3.5 w-3.5 text-tertiary" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search"
            aria-label="Search people"
            className="w-full bg-transparent text-13 text-primary outline-none placeholder:text-placeholder"
          />
        </div>
      </div>
      <div className="flex-1 space-y-0.5 overflow-y-auto p-2">
        {history.map((c) =>
          row(
            c.user_id,
            <>
              <span className="flex items-baseline gap-2">
                <span
                  className={cn(
                    "min-w-0 flex-1 truncate text-13",
                    c.unread ? "font-semibold text-primary" : "font-medium text-primary"
                  )}
                >
                  {nameOf(c.user_id)}
                </span>
                <span className={cn("flex-shrink-0 text-11", c.unread ? "text-accent-primary" : "text-tertiary")}>
                  {shortTime(c.last_message.created_at)}
                </span>
              </span>
              <span className="mt-0.5 flex items-center gap-2">
                <span className={cn("min-w-0 flex-1 truncate text-12", c.unread ? "text-primary" : "text-tertiary")}>
                  {c.last_message.mine && <span className="text-tertiary">You: </span>}
                  {c.last_message.body}
                </span>
                {c.unread > 0 && (
                  <span className="grid h-5 min-w-5 place-items-center rounded-full bg-accent-primary px-1.5 text-10 font-semibold text-on-color">
                    {c.unread}
                  </span>
                )}
              </span>
            </>,
            c.unread
          )
        )}
        {others.length > 0 && (
          <>
            <p className="px-3 pt-3 pb-1 text-11 font-semibold tracking-wide text-tertiary uppercase">People</p>
            {others.map((id) =>
              row(id, <span className="block truncate text-13 font-medium text-primary">{nameOf(id)}</span>)
            )}
          </>
        )}
        {conversations && history.length === 0 && others.length === 0 && (
          <p className="px-3 py-6 text-center text-12 text-tertiary">{term ? "No one found" : "No chats yet"}</p>
        )}
      </div>
    </aside>
  );
});
