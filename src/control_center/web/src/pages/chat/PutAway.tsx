/**
 * @file The chats that are not in the list (decision 272). An archived chat still opens and waits
 * here until it is put back. A deleted one can be put back until its time is up; then it is gone
 * for good. "Delete for good" does that now, after a hold in a sheet that says it can't be undone.
 */
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import type { ChatPutAway, Thread } from "../../api/types";
import { HoldButton } from "../../components/HoldButton";
import { REFLOW, Reflow } from "../../components/Reflow";
import { Sheet } from "../../components/Sheet";
import { chatPath } from "../../components/ThreadCard";
import { m } from "../../design/motion";
import { useShelf } from "./useShelf";

const DAY_MS = 24 * 3600 * 1000;

/** "Gone in 4 days", counted to when the chat is gone for good. */
function goneIn(at: string, now = Date.now()): string {
  const days = Math.ceil((Date.parse(at) - now) / DAY_MS);
  if (days <= 1) return "Gone within a day";
  return `Gone in ${days} days`;
}

/** The sheet that deletes one chat for good. */
function PurgeSheet({ thread, onClose }: { thread: Thread | null; onClose: () => void }) {
  const { change, busy } = useShelf();
  const purge = async () => {
    if (thread) await change(thread, "purge");
    onClose();
  };
  return (
    <Sheet open={thread !== null} title="Delete for good?" onClose={onClose}>
      <p>
        “{thread?.title}” will be gone, with everything said in it. Notes you saved from it stay in
        Memory.
      </p>
      <HoldButton label="Delete for good" disabled={busy} onConfirm={() => void purge()} />
    </Sheet>
  );
}

/** One chat that was put away: its name, when it goes, and the ways back or out. */
function AwayRow(props: { thread: Thread; goneAt?: string; onPurge?: () => void }) {
  const { thread, goneAt, onPurge } = props;
  const { putBack, busy } = useShelf();
  return (
    <m.li {...REFLOW} className="row away-row">
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        {goneAt ? (
          <span className="row-title">{thread.title}</span>
        ) : (
          <Link to={chatPath(thread)} className="row-title">
            {thread.title}
          </Link>
        )}
        {goneAt && <span className="muted small">{goneIn(goneAt)}</span>}
      </span>
      <button
        type="button"
        className="btn compact"
        aria-label={`Put back ${thread.title}`}
        disabled={busy}
        onClick={() => void putBack(thread)}
      >
        Put back
      </button>
      {onPurge && (
        <button
          type="button"
          className="btn ghost icon"
          aria-label={`Delete ${thread.title} for good`}
          onClick={onPurge}
        >
          <Trash2 size={18} aria-hidden="true" />
        </button>
      )}
    </m.li>
  );
}

const WORDS = {
  archived: {
    title: "Archived chats",
    about: () => "Hidden from the list until you put them back.",
  },
  deleted: {
    title: "Deleted chats",
    about: (days: number) => `Kept for ${days} days, then gone for good.`,
  },
};

interface AwayItem {
  thread: Thread;
  gone_at?: string;
}

/** The archived chats, or the deleted ones. */
export function PutAway({ away, view }: { away: ChatPutAway; view: "archived" | "deleted" }) {
  const [purging, setPurging] = useState<Thread | null>(null);
  const { title, about } = WORDS[view];
  const items: AwayItem[] =
    view === "deleted" ? away.deleted : away.archived.map((thread) => ({ thread }));
  return (
    <section className="card chat-away stack" aria-label={title}>
      <header className="stack" style={{ ["--gap" as string]: "2px" }}>
        <h2>{title}</h2>
        <p className="muted small">{about(away.keep_days)}</p>
      </header>
      {items.length === 0 && <p className="muted">Nothing here.</p>}
      <ul className="thread-rows">
        <Reflow>
          {items.map(({ thread, gone_at }) => (
            <AwayRow
              key={thread.id}
              thread={thread}
              goneAt={gone_at}
              onPurge={gone_at ? () => setPurging(thread) : undefined}
            />
          ))}
        </Reflow>
      </ul>
      <PurgeSheet thread={purging} onClose={() => setPurging(null)} />
    </section>
  );
}
