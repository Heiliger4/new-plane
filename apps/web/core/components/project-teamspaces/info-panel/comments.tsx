import { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";
import { sortBy } from "lodash-es";
import { observer } from "mobx-react";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
import { Trash2 } from "lucide-react";
import { EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EUserProjectRoles } from "@plane/types";
import { Avatar, TextArea } from "@plane/ui";
import { calculateTimeAgo, cn, getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser, useUserPermissions } from "@/hooks/store/user";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string };

/** display name -> user id of the people tagged while writing */
type TTagged = Record<string, string>;
type TMentionQuery = { start: number; text: string };

const teamspaceService = new ProjectTeamspaceService();
const MAX_SUGGESTIONS = 6;

const escapeHtml = (value: string) =>
  value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/**
 * Plain text comment -> minimal HTML (one paragraph per line). Tagged people (@name) become the same mention tags the
 * editor writes, so the server knows whom to notify; the server sanitizes the HTML again.
 */
export const toCommentHtml = (value: string, tagged: TTagged) => {
  // longest names first, so "@Ana Lee" wins over "@Ana"
  const names = sortBy(Object.keys(tagged), (name) => -name.length);
  return value
    .trim()
    .split(/\n+/)
    .map((line) => {
      let html = "";
      let index = 0;
      while (index < line.length) {
        const name =
          // "@name" only at the start or after a space or punctuation, never inside a word or an email address
          line[index] === "@" && (index === 0 || !/[\p{L}\p{N}_.]/u.test(line[index - 1]))
            ? names.find((candidate) => {
                if (!line.startsWith(`@${candidate}`, index)) return false;
                const next = line[index + candidate.length + 1];
                return next === undefined || !/[\p{L}\p{N}_]/u.test(next);
              })
            : undefined;
        if (name) {
          html += `<mention-component entity_name="user_mention" entity_identifier="${escapeHtml(tagged[name])}">@${escapeHtml(name)}</mention-component>`;
          index += name.length + 1;
        } else {
          html += escapeHtml(line[index]);
          index += 1;
        }
      }
      return `<p>${html}</p>`;
    })
    .join("");
};

/** The comment's text with tagged people highlighted, read from its HTML without ever inserting that HTML */
function CommentBody(props: { html: string; fallback: string; nameOf: (userId: string) => string | undefined }) {
  const { html, fallback, nameOf } = props;
  const paragraphs = useMemo(() => {
    if (typeof DOMParser === "undefined" || !html) return null;
    const body = new DOMParser().parseFromString(html, "text/html").body;
    const blocks = Array.from(body.children).length ? Array.from(body.children) : [body];
    return blocks.map((block, blockIndex) => ({
      id: `block-${blockIndex}`,
      parts: Array.from(block.childNodes).map((node, nodeIndex) => {
        const id = `part-${blockIndex}-${nodeIndex}`;
        if (node instanceof Element && node.tagName.toLowerCase() === "mention-component") {
          const userId = node.getAttribute("entity_identifier") ?? "";
          const label = nameOf(userId) ?? node.textContent?.replace(/^@/, "") ?? "someone";
          return {
            id,
            node: (
              <span className="rounded bg-accent-primary/10 px-1 font-medium text-accent-primary">@{label}</span>
            ) as ReactNode,
          };
        }
        return { id, node: node.textContent as ReactNode };
      }),
    }));
  }, [html, nameOf]);

  if (!paragraphs) return <p className="text-13 whitespace-pre-wrap text-secondary">{fallback}</p>;
  return (
    <div className="space-y-1 text-13 break-words whitespace-pre-wrap text-secondary">
      {paragraphs.map((paragraph) => (
        <p key={paragraph.id}>
          {paragraph.parts.map((part) => (
            <Fragment key={part.id}>{part.node}</Fragment>
          ))}
        </p>
      ))}
    </div>
  );
}

export const ProjectTeamspaceComments = observer(function ProjectTeamspaceComments(props: Props) {
  const { workspaceSlug, projectId, teamspaceId } = props;
  const [value, setValue] = useState("");
  const [tagged, setTagged] = useState<TTagged>({});
  const [query, setQuery] = useState<TMentionQuery | null>(null);
  const [activeIndex, setActiveIndex] = useState(0);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const textAreaRef = useRef<HTMLTextAreaElement>(null);
  // where the caret goes once a picked name is in the box
  const pendingCaretRef = useRef<number | null>(null);
  const {
    getUserDetails,
    project: { getProjectMemberIds },
  } = useMember();
  const { data: currentUser } = useUser();
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  // a notification links here with ?comment=<id>
  const searchParams = useSearchParams();
  const focusedCommentId = searchParams.get("comment");

  const swrKey = `PROJECT_TEAMSPACE_COMMENTS_${teamspaceId}`;
  const {
    data: comments,
    mutate,
    isLoading,
  } = useSWR(swrKey, () => teamspaceService.getComments(workspaceSlug, projectId, teamspaceId));

  const nameOf = (userId: string) => getUserDetails(userId)?.display_name;

  // the people who can be tagged: the project's admins and members (guests can't see the discussion)
  const suggestions = useMemo(() => {
    if (!query) return [];
    const text = query.text.toLowerCase();
    return (getProjectMemberIds(projectId, false) ?? [])
      .filter((userId) => userId !== currentUser?.id)
      .map((userId) => getUserDetails(userId))
      .filter((user): user is NonNullable<typeof user> => Boolean(user?.display_name))
      .filter((user) =>
        [user.display_name, user.first_name, user.last_name].some((part) => part?.toLowerCase().startsWith(text))
      )
      .slice(0, MAX_SUGGESTIONS);
  }, [query, getProjectMemberIds, projectId, currentUser?.id, getUserDetails]);

  // scroll to, and briefly highlight, the comment a notification pointed at
  useEffect(() => {
    if (!focusedCommentId || !comments?.length) return;
    document.getElementById(`teamspace-comment-${focusedCommentId}`)?.scrollIntoView({ block: "center" });
  }, [focusedCommentId, comments?.length]);

  const updateQuery = (text: string, caret: number) => {
    const match = /(^|\s)@([^\s@]{0,30})$/.exec(text.slice(0, caret));
    setQuery(match ? { start: caret - match[2].length - 1, text: match[2] } : null);
    setActiveIndex(0);
  };

  const pick = (userId: string) => {
    const user = getUserDetails(userId);
    const element = textAreaRef.current;
    if (!user?.display_name || !query || !element) return;
    const caret = element.selectionStart ?? value.length;
    const insert = `@${user.display_name} `;
    const next = value.slice(0, query.start) + insert + value.slice(caret);
    setValue(next);
    setTagged((current) => ({ ...current, [user.display_name]: userId }));
    setQuery(null);
    pendingCaretRef.current = query.start + insert.length;
  };

  // right after the box shows the picked name, before the next key press
  useLayoutEffect(() => {
    const position = pendingCaretRef.current;
    const element = textAreaRef.current;
    if (position === null || !element) return;
    pendingCaretRef.current = null;
    element.focus();
    element.setSelectionRange(position, position);
  }, [value]);

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (!query || suggestions.length === 0) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActiveIndex((index) => (index + step + suggestions.length) % suggestions.length);
    } else if (event.key === "Enter" || event.key === "Tab") {
      event.preventDefault();
      pick(suggestions[activeIndex].id);
    } else if (event.key === "Escape") {
      event.preventDefault();
      setQuery(null);
    }
  };

  const handleSubmit = async () => {
    if (!value.trim()) return;
    setIsSubmitting(true);
    try {
      const comment = await teamspaceService.createComment(
        workspaceSlug,
        projectId,
        teamspaceId,
        toCommentHtml(value, tagged)
      );
      await mutate([...(comments ?? []), comment], { revalidate: false });
      setValue("");
      setTagged({});
      setQuery(null);
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "The comment could not be posted." });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async (commentId: string) => {
    try {
      await teamspaceService.deleteComment(workspaceSlug, projectId, teamspaceId, commentId);
      await mutate(
        (comments ?? []).filter((comment) => comment.id !== commentId),
        { revalidate: false }
      );
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "The comment could not be deleted." });
    }
  };

  const listId = "teamspace-comment-mentions";
  const showSuggestions = query !== null && suggestions.length > 0;

  return (
    <div className="space-y-4">
      {isLoading && <p className="text-13 text-tertiary">Loading comments…</p>}
      {!isLoading && (comments ?? []).length === 0 && (
        <p className="text-13 text-tertiary">No comments yet. Start the team discussion.</p>
      )}
      <ul className="space-y-3">
        {(comments ?? []).map((comment) => {
          const author = getUserDetails(comment.actor);
          const canDelete = comment.actor === currentUser?.id || isAdmin;
          return (
            <li
              key={comment.id}
              id={`teamspace-comment-${comment.id}`}
              className={cn("group flex gap-2 rounded-md transition-colors", {
                "bg-accent-primary/10 ring-1 ring-accent-strong/40": comment.id === focusedCommentId,
              })}
            >
              <Avatar src={getFileURL(author?.avatar_url ?? "")} name={author?.display_name} size="md" />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 text-12">
                  <span className="font-medium text-primary">{author?.display_name ?? "Member"}</span>
                  <span className="text-tertiary">{calculateTimeAgo(comment.created_at)}</span>
                  {canDelete && (
                    <button
                      type="button"
                      className="ml-auto hidden text-tertiary group-hover:block hover:text-danger-primary"
                      onClick={() => void handleDelete(comment.id)}
                      aria-label="Delete comment"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
                <CommentBody html={comment.comment_html} fallback={comment.comment_stripped} nameOf={nameOf} />
              </div>
            </li>
          );
        })}
      </ul>
      <div className="space-y-2">
        <div>
          <TextArea
            ref={textAreaRef}
            id="teamspace-comment"
            name="comment"
            value={value}
            onChange={(event) => {
              setValue(event.target.value);
              updateQuery(event.target.value, event.target.selectionStart ?? event.target.value.length);
            }}
            onKeyDown={handleKeyDown}
            onBlur={() => setQuery(null)}
            placeholder="Add a comment. Type @ to mention someone."
            aria-label="Comment"
            aria-autocomplete="list"
            aria-controls={showSuggestions ? listId : undefined}
            aria-activedescendant={showSuggestions ? `${listId}-${suggestions[activeIndex]?.id}` : undefined}
            className="min-h-20 w-full resize-none text-13"
          />
          {/* under the box, in the flow: the panel scrolls, so a list popping up above it would be cut off */}
          {showSuggestions && (
            <ul
              id={listId}
              role="listbox"
              aria-label="Members to mention"
              className="mt-1 w-full overflow-hidden rounded-md border border-subtle bg-surface-1 py-1 shadow-raised-200"
            >
              {suggestions.map((user, index) => (
                <li
                  key={user.id}
                  id={`${listId}-${user.id}`}
                  role="option"
                  aria-selected={index === activeIndex}
                  className={cn("flex cursor-pointer items-center gap-2 px-2 py-1.5 text-13", {
                    "bg-layer-1": index === activeIndex,
                  })}
                  onMouseDown={(event) => {
                    // keep the focus in the text box
                    event.preventDefault();
                    pick(user.id);
                  }}
                  onMouseEnter={() => setActiveIndex(index)}
                >
                  <Avatar src={getFileURL(user.avatar_url ?? "")} name={user.display_name} size="sm" />
                  <span className="truncate text-primary">{user.display_name}</span>
                  {(user.first_name || user.last_name) && (
                    <span className="truncate text-tertiary">
                      {[user.first_name, user.last_name].filter(Boolean).join(" ")}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="flex justify-end">
          <Button
            variant="primary"
            size="sm"
            loading={isSubmitting}
            disabled={!value.trim()}
            onClick={() => void handleSubmit()}
          >
            Comment
          </Button>
        </div>
      </div>
    </div>
  );
});
