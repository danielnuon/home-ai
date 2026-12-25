/**
 * @file What the Owner can do to a chat as a whole (decision 272): pin, rename, archive and delete.
 * The list's rows and an open chat's "…" menu offer the same actions. Archiving and deleting
 * happen at once with Undo; only "Delete for good" can't be undone, and it is asked about first
 * (`PutAway.tsx`). A server that can't do this yet sends no `put_away`, and nothing is offered.
 */
import { Archive, ArchiveRestore, Pencil, Pin, PinOff, Trash2 } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import type { ChatThread, Thread } from "../../api/types";
import type { MoreAction } from "../../components/MoreMenu";
import { Sheet } from "../../components/Sheet";
import { useToast } from "../../components/Toasts";

/** Changes to chats, each answered with the lead's list. */
export function useShelf() {
  const { run, busy } = useAction<ChatThread>({ refresh: ["chat", "work"] });
  const toast = useToast();
  const change = (thread: Thread, path: string, body?: unknown) =>
    run(() =>
      send<ChatThread>(body ? "PUT" : "POST", `/chat/${thread.lead_id}/${thread.id}/${path}`, body),
    );
  const putBack = async (thread: Thread) => {
    if (await change(thread, "put-back")) toast({ message: `“${thread.title}” is back` });
  };
  const putAway = async (thread: Thread, how: "archive" | "delete") => {
    if (!(await change(thread, how))) return false;
    const said = how === "archive" ? "Archived" : "Deleted";
    toast({
      message: `${said} “${thread.title}”`,
      undo: () => void change(thread, "put-back"),
    });
    return true;
  };
  return { busy, change, putBack, putAway };
}

/** The sheet that gives a chat another name. */
function RenameSheet({ thread, onClose }: { thread: Thread | null; onClose: () => void }) {
  return (
    <Sheet open={thread !== null} title="Rename chat" onClose={onClose}>
      {thread && <RenameForm thread={thread} onClose={onClose} />}
    </Sheet>
  );
}

function RenameForm({ thread, onClose }: { thread: Thread; onClose: () => void }) {
  const { change, busy } = useShelf();
  const [title, setTitle] = useState(thread.title);
  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (await change(thread, "title", { title })) onClose();
  };
  return (
    <form className="stack" onSubmit={(event) => void save(event)}>
      <input
        className="field"
        aria-label="Name"
        value={title}
        maxLength={80}
        onChange={(event) => setTitle(event.target.value)}
      />
      <button type="submit" className="btn primary" disabled={busy || !title.trim()}>
        Save
      </button>
    </form>
  );
}

/**
 * The "…" menu items for one chat, and the rename sheet they open.
 *
 * @param thread - The chat; null for a new one, which has nothing to manage.
 * @param chat - The lead's chats, which say whether this server can manage them.
 * @param onAway - Runs once the chat has left the list, such as to close it.
 * @returns The items, none when there is nothing to offer, and the sheet to render.
 */
export function useChatActions(
  thread: Thread | null,
  chat: ChatThread,
  onAway?: () => void,
): { actions: MoreAction[]; sheet: ReactNode } {
  const shelf = useShelf();
  const [renaming, setRenaming] = useState<Thread | null>(null);
  if (!thread || !chat.put_away) return { actions: [], sheet: null };
  const leave = async (how: "archive" | "delete") => {
    if (await shelf.putAway(thread, how)) onAway?.();
  };
  const archived = chat.put_away.archived.some((item) => item.id === thread.id);
  const pin = {
    label: thread.pinned ? "Unpin" : "Pin",
    icon: thread.pinned ? PinOff : Pin,
    onSelect: () => void shelf.change(thread, "pinned", { pinned: !thread.pinned }),
  };
  const actions: MoreAction[] = [
    ...(archived ? [] : [pin]),
    { label: "Rename", icon: Pencil, onSelect: () => setRenaming(thread) },
    archived
      ? { label: "Put back", icon: ArchiveRestore, onSelect: () => void shelf.putBack(thread) }
      : { label: "Archive", icon: Archive, onSelect: () => void leave("archive") },
  ];
  // A thread that is a case, an idea or a work item holds more than words, so it is only hidden.
  if (thread.kind === "conversation") {
    actions.push({
      label: "Delete",
      icon: Trash2,
      destructive: true,
      onSelect: () => void leave("delete"),
    });
  }
  return { actions, sheet: <RenameSheet thread={renaming} onClose={() => setRenaming(null)} /> };
}
