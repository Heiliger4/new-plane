import { useState } from "react";
import { Check, MessageSquare, Pencil, Plus, Trash2, X } from "lucide-react";
// plane imports
import { cn } from "@plane/utils";
// services
import type { TAssistantConversation } from "@/services/ceo-assistant.service";

type Props = {
  conversations: TAssistantConversation[] | undefined;
  activeId: string | null;
  onOpen: (id: string) => void;
  onNew: () => void;
  onRename: (id: string, title: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
};

/** Groups conversations by how recent they are, like most chat apps. */
const bucketOf = (iso: string) => {
  const days = (Date.now() - new Date(iso).getTime()) / 86_400_000;
  if (days < 1) return "Today";
  if (days < 2) return "Yesterday";
  if (days < 7) return "This week";
  if (days < 31) return "This month";
  return "Older";
};

/** The C-Suite's saved conversations with Griffin: open one to continue it, rename or delete it. */
export function AssistantHistory(props: Props) {
  const { conversations, activeId, onOpen, onNew, onRename, onDelete } = props;
  const [editing, setEditing] = useState<{ id: string; title: string } | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState<string | null>(null);

  const groups = (conversations ?? []).reduce<Record<string, TAssistantConversation[]>>((acc, conversation) => {
    (acc[bucketOf(conversation.last_message_at)] ??= []).push(conversation);
    return acc;
  }, {});

  return (
    <div className="flex h-full flex-col">
      <div className="p-3">
        <button
          type="button"
          onClick={onNew}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-subtle bg-surface-1/80 px-3 py-2 text-13 font-medium text-primary transition-colors hover:border-[rgba(160,58,67,0.7)] hover:bg-[rgba(160,58,67,0.1)]"
        >
          <Plus className="h-3.5 w-3.5" /> New conversation
        </button>
      </div>

      <div className="vertical-scrollbar scrollbar-sm min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {!conversations ? (
          <div className="space-y-2 px-1">
            {[0, 1, 2].map((index) => (
              <span key={index} className="block h-8 animate-pulse rounded-md bg-layer-1" />
            ))}
          </div>
        ) : conversations.length === 0 ? (
          <p className="px-3 py-6 text-center text-12 text-tertiary">
            Your conversations are saved here, for you only.
          </p>
        ) : (
          Object.entries(groups).map(([bucket, items]) => (
            <div key={bucket} className="mb-3">
              <p className="tracking-wider px-2 pb-1 text-10 font-semibold text-tertiary uppercase">{bucket}</p>
              {items.map((conversation) => {
                const isActive = conversation.id === activeId;
                if (editing?.id === conversation.id)
                  return (
                    <form
                      key={conversation.id}
                      className="flex items-center gap-1 rounded-md bg-layer-1 px-1.5 py-1"
                      onSubmit={(event) => {
                        event.preventDefault();
                        void onRename(conversation.id, editing.title).then(() => setEditing(null));
                      }}
                    >
                      <input
                        // eslint-disable-next-line jsx-a11y/no-autofocus
                        autoFocus
                        value={editing.title}
                        onChange={(event) => setEditing({ id: conversation.id, title: event.target.value })}
                        onKeyDown={(event) => event.key === "Escape" && setEditing(null)}
                        className="min-w-0 flex-1 bg-transparent px-1 text-12 text-primary outline-none"
                      />
                      <button
                        type="submit"
                        className="rounded-sm p-1 text-secondary hover:text-primary"
                        aria-label="Save name"
                      >
                        <Check className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditing(null)}
                        className="rounded-sm p-1 text-secondary hover:text-primary"
                        aria-label="Cancel"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </form>
                  );
                return (
                  <div
                    key={conversation.id}
                    className={cn(
                      "group relative flex items-center rounded-md transition-colors",
                      isActive ? "bg-[rgba(160,58,67,0.14)]" : "hover:bg-layer-1"
                    )}
                  >
                    {isActive && (
                      <span className="absolute top-1.5 bottom-1.5 left-0 w-0.5 rounded-full bg-[rgb(160,58,67)]" />
                    )}
                    <button
                      type="button"
                      onClick={() => onOpen(conversation.id)}
                      className="flex min-w-0 flex-1 items-center gap-2 px-2.5 py-1.5 text-left"
                      title={conversation.title}
                    >
                      <MessageSquare className="h-3.5 w-3.5 flex-shrink-0 text-tertiary" />
                      <span
                        className={cn("truncate text-12", isActive ? "font-medium text-primary" : "text-secondary")}
                      >
                        {conversation.title}
                      </span>
                    </button>
                    {confirmingDelete === conversation.id ? (
                      <span className="flex flex-shrink-0 items-center gap-0.5 pr-1">
                        <button
                          type="button"
                          onClick={() => void onDelete(conversation.id).then(() => setConfirmingDelete(null))}
                          className="rounded-sm px-1.5 py-0.5 text-11 font-medium text-danger-primary hover:bg-layer-2"
                        >
                          Delete
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmingDelete(null)}
                          className="rounded-sm p-1 text-tertiary hover:text-primary"
                          aria-label="Keep"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </span>
                    ) : (
                      <span className="hidden flex-shrink-0 items-center gap-0.5 pr-1 group-hover:flex">
                        <button
                          type="button"
                          onClick={() => setEditing({ id: conversation.id, title: conversation.title })}
                          className="rounded-sm p-1 text-tertiary hover:text-primary"
                          aria-label={`Rename ${conversation.title}`}
                        >
                          <Pencil className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmingDelete(conversation.id)}
                          className="rounded-sm p-1 text-tertiary hover:text-danger-primary"
                          aria-label={`Delete ${conversation.title}`}
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
