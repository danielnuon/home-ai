/**
 * @file The lead's chats (spec 15.8.9; decision 272): New chat, a field that finds one by its name,
 * then the pinned ones and the rest by when something last happened in them. Archived and deleted
 * chats are one press away at the end. Each row's "…" button, a right-click or press-and-hold
 * opens what can be done with the chat.
 */
import { Archive, ChevronRight, Search, SquarePen, Trash2, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { ChatThread, Thread } from "../../api/types";
import { useMoreMenu } from "../../components/MoreMenu";
import { REFLOW, Reflow, Swap } from "../../components/Reflow";
import { chatPath, THREAD_STATE } from "../../components/ThreadCard";
import { m } from "../../design/motion";
import { StatusText } from "../../design/status";
import { useChatActions } from "./useShelf";

/** The `thread` value for a chat that has no thread yet; it gets one with its first message. */
export const NEW_CHAT = "new";
/** The `thread` value for the archived chats. */
export const ARCHIVED = "archived";
/** The `thread` value for the deleted chats. */
export const DELETED = "deleted";

const DAY_MS = 24 * 3600 * 1000;

const time = (thread: Thread) => Date.parse(thread.last_activity ?? "") || 0;

/** The heading a chat is listed under. */
function headingOf(thread: Thread, now: Date): string {
  if (thread.pinned) return "Pinned";
  const at = time(thread);
  if (at >= new Date(now).setHours(0, 0, 0, 0)) return "Today";
  return now.getTime() - at < 7 * DAY_MS ? "This week" : "Earlier";
}

/** The chats under their headings, the latest first; headings without a chat are left out. */
export function grouped(threads: Thread[], now = new Date()): [string, Thread[]][] {
  const latest = [...threads].sort((a, b) => time(b) - time(a));
  return ["Pinned", "Today", "This week", "Earlier"]
    .map((heading): [string, Thread[]] => [
      heading,
      latest.filter((thread) => headingOf(thread, now) === heading),
    ])
    .filter(([, found]) => found.length > 0);
}

/** One chat: its title and state, what is happening in it, and its "…" menu. */
function ThreadRow(props: { thread: Thread; chat: ChatThread; current: boolean }) {
  const { thread, chat, current } = props;
  const navigate = useNavigate();
  // Archiving or deleting the chat that is open beside the list closes it.
  const close = () => navigate(`/chat?lead=${chat.lead.id}`, { replace: true });
  const { actions, sheet } = useChatActions(thread, chat, current ? close : undefined);
  const { triggerProps, button, menu } = useMoreMenu(actions, thread.title);
  const manage = actions.length > 0;
  return (
    <m.li {...REFLOW} className="thread-item">
      <Link
        to={chatPath(thread)}
        className="thread-row stack"
        aria-current={current ? "page" : undefined}
        {...(manage ? triggerProps : {})}
      >
        <span className="row">
          <span className="row-title grow thread-row-title">{thread.title}</span>
          {thread.temporary_until && <span className="tag tiny">Temporary</span>}
          <StatusText value={THREAD_STATE[thread.state]} className="tiny" />
        </span>
        <span className="muted small thread-row-detail">{thread.detail}</span>
      </Link>
      {manage && button}
      {menu}
      {sheet}
    </m.li>
  );
}

/** The way to the archived or the deleted chats, with how many there are. */
function AwayLink(props: { to: string; label: string; count: number; icon: LucideIcon }) {
  const { to, label, count, icon: Icon } = props;
  return (
    <Link to={to} className="thread-away row">
      <Icon size={18} aria-hidden="true" />
      <span className="grow">{label}</span>
      <span className="muted small">{count}</span>
      <ChevronRight size={16} className="muted" aria-hidden="true" />
    </Link>
  );
}

/** The archived and deleted chats' links, when there are any. */
function Away({ chat }: { chat: ChatThread }) {
  const { archived = [], deleted = [] } = chat.put_away ?? {};
  const to = (view: string) => `/chat?lead=${chat.lead.id}&thread=${view}`;
  if (archived.length + deleted.length === 0) return null;
  return (
    <div className="thread-put-away">
      {archived.length > 0 && (
        <AwayLink to={to(ARCHIVED)} label="Archived" count={archived.length} icon={Archive} />
      )}
      {deleted.length > 0 && (
        <AwayLink to={to(DELETED)} label="Deleted" count={deleted.length} icon={Trash2} />
      )}
    </div>
  );
}

/** What the list says when no chat is in it, or none has the words looked for. */
function Nothing({ chat, words }: { chat: ChatThread; words: string }) {
  if (!words) return <p className="muted small">No chats with {chat.lead.name} yet.</p>;
  return (
    <p className="muted small">
      No chat is named that.{" "}
      <Link to={`/search?q=${encodeURIComponent(words)}`}>Search everything for “{words}”</Link>
    </p>
  );
}

/** The lead's chats, with New chat and the search field on top. */
export function ThreadList({ chat, current }: { chat: ChatThread; current: string | null }) {
  const [find, setFind] = useState("");
  const words = find.trim();
  const found = chat.threads.filter((thread) =>
    thread.title.toLowerCase().includes(words.toLowerCase()),
  );
  return (
    <nav className="chat-threads stack" aria-label={`Chats with ${chat.lead.name}`}>
      <Link
        to={`/chat?lead=${chat.lead.id}&thread=${NEW_CHAT}`}
        className="btn new-chat"
        aria-current={current === NEW_CHAT ? "page" : undefined}
      >
        <SquarePen size={16} aria-hidden="true" />
        New chat
      </Link>
      {chat.threads.length > 0 && (
        <label className="search-field chat-find">
          <Search size={16} className="muted" aria-hidden="true" />
          <input
            type="search"
            className="grow"
            aria-label="Search chats"
            placeholder="Search chats"
            value={find}
            onChange={(event) => setFind(event.target.value)}
          />
        </label>
      )}
      <Swap id={`${chat.lead.id}:${found.length === 0 ? "none" : "some"}`} className="stack">
        {found.length === 0 ? (
          <Nothing chat={chat} words={words} />
        ) : (
          <ul className="thread-rows">
            <Reflow>
              {grouped(found).flatMap(([heading, threads]) => [
                <m.li key={heading} {...REFLOW} className="thread-heading muted small">
                  {heading}
                </m.li>,
                ...threads.map((thread) => (
                  <ThreadRow
                    key={thread.id}
                    thread={thread}
                    chat={chat}
                    current={thread.id === current}
                  />
                )),
              ])}
            </Reflow>
          </ul>
        )}
      </Swap>
      <Away chat={chat} />
    </nav>
  );
}
