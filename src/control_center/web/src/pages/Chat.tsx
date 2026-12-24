/**
 * @file Chat: talk to one of the five leads in plain words (design: Chat; spec 7.16, rule 12).
 *
 * It reads like a messaging app: a row of contact circles at the top, one per lead, each with
 * the lead's face, live state and what they are doing; under the lead picked, that lead's threads
 * with their states and New chat; then the conversation and the message box. Every chat is a
 * thread (spec 15.8.1, 15.8.9): picking one continues it, and New starts one with the first message.
 * On a phone the list and the conversation are two screens, as in a messaging app, and the
 * conversation is the screen itself rather than a card: its title stays pinned at the top with a
 * way back to where it was opened from, and the message box has the bottom of the screen to itself, without the
 * tab bar, the search field or Wayfinder (decision 270). On wider screens the list sits beside the conversation.
 * The reply streams in over the event stream as the lead writes it. When a request needs the
 * Owner's approval, the lead's message links to the approval card rather than acting. New
 * messages rise in; nothing pops (spec 7.14). The Memory tab lists the Owner's saved notes
 * (15.9.7).
 */
import { ChevronLeft, SquarePen } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useChat } from "../api/queries";
import type { ChatLead, ChatMessage, ChatThread, Thread } from "../api/types";
import { Avatar, STATE_WORDS } from "../components/Avatar";
import { Segmented } from "../components/Controls";
import { Page } from "../components/Page";
import { QueryState } from "../components/QueryState";
import { chatPath, THREAD_STATE } from "../components/ThreadCard";
import { AnimatePresence, m } from "../design/motion";
import { Reflow, REFLOW, Swap } from "../components/Reflow";
import { StatusText } from "../design/status";
import { useLayout } from "../design/useLayout";
import { scroller } from "../shell/scroll";
import { useBack } from "../shell/trail";
import { Composer, OnTheScreen } from "./chat/Composer";
import { LaterMessage, steeringMessage } from "./chat/Later";
import { Message, useChatControl } from "./chat/Message";
import { MemoryView } from "./chat/MemoryView";
import { ChatMenu, PrivateSwitch, TemporaryBanner } from "./chat/Privacy";

type Control = ReturnType<typeof useChatControl>;

const DEFAULT_LEAD = "atlas";

/** The `thread` value for a chat that has no thread yet; it gets one with its first message. */
const NEW_CHAT = "new";

/**
 * Keeps the newest message in view without fighting the reader. On a wide screen the messages
 * scroll in their own panel, which is moved directly so the page never jumps. On a phone there is
 * one scroller, the page, so a reply follows the conversation only while the Owner is already at
 * the bottom (or has just opened it, or just sent something), and never pulls them away from what
 * they scrolled up to read.
 */
function useFollowNewest(openKey: string, change: unknown, ownerLast: string | undefined) {
  const list = useRef<HTMLOListElement>(null);
  const end = useRef<HTMLLIElement>(null);
  const opened = useRef<string | null>(null);
  const sent = useRef(ownerLast);
  useEffect(() => {
    const panel = list.current;
    if (!panel) return;
    if (getComputedStyle(panel).overflowY === "auto") {
      panel.scrollTop = panel.scrollHeight;
      return;
    }
    const page = scroller();
    const atBottom = page.scrollHeight - page.clientHeight - page.scrollTop < 160;
    const justSent = sent.current !== ownerLast;
    if (atBottom || justSent || opened.current !== openKey) {
      end.current?.scrollIntoView?.({ block: "end" });
    }
    opened.current = openKey;
    sent.current = ownerLast;
  }, [openKey, change, ownerLast]);
  return { list, end };
}

/** What the conversation shows, its newest messages, and a key that changes as its end grows. */
function feed({ messages, later }: ChatThread) {
  const newest = (author: ChatMessage["author"]) =>
    messages.findLast((message) => message.author === author)?.id;
  const last = messages.at(-1);
  return {
    // A reply stopped before its first word, such as by a new message, leaves nothing to read.
    shown: messages.filter(
      (message) => !(message.author === "lead" && message.stopped && !message.text),
    ),
    latest: newest("lead"),
    latestMine: newest("owner"),
    end: [last?.id, last?.text.length, last?.steps.length, later?.length].join(":"),
  };
}

/** The conversation's messages, kept scrolled to the newest. */
function Messages({ thread, control }: { thread: ChatThread; control: Control }) {
  const { shown, latest, latestMine, end: tail } = feed(thread);
  const steering = steeringMessage(thread);
  const { list, end } = useFollowNewest(
    thread.thread?.id ?? `${thread.lead.id}:${NEW_CHAT}`,
    tail,
    latestMine,
  );
  return (
    <ol ref={list} className="messages" aria-live="polite">
      {thread.messages.length === 0 && (
        <li className="empty">
          Ask {thread.lead.name} anything, or ask them to do something for you.
        </li>
      )}
      <AnimatePresence initial={false}>
        {shown.map((message) => (
          <Message
            key={message.id}
            message={message}
            chat={thread}
            control={control}
            latest={message.id === latest}
            steering={message.id === steering}
          />
        ))}
        {thread.later?.map((item) => (
          <LaterMessage key={item.id} item={item} control={control} />
        ))}
      </AnimatePresence>
      <li ref={end} className="messages-end" aria-hidden="true" />
    </ol>
  );
}

/** The leads as contact circles: face, live state, and what each is doing. */
function Contacts({
  leads,
  current,
  onPick,
}: {
  leads: ChatLead[];
  current: string;
  onPick: (id: string) => void;
}) {
  return (
    <div className="contacts" role="group" aria-label="Leads">
      {leads.map((lead) => (
        <button
          key={lead.id}
          type="button"
          className="contact"
          aria-pressed={lead.id === current}
          onClick={() => onPick(lead.id)}
        >
          <Avatar department={lead.department} state={lead.state} name={lead.name} size={48} />
          <span className="small row-title">{lead.name}</span>
          <span className="tiny muted contact-now">{lead.now || STATE_WORDS[lead.state]}</span>
        </button>
      ))}
    </div>
  );
}

/** One of the lead's threads in the list: its title and state, and what is happening in it. */
function ThreadRow({ thread, current }: { thread: Thread; current: boolean }) {
  return (
    <m.li {...REFLOW}>
      <Link
        to={chatPath(thread)}
        className="thread-row stack"
        aria-current={current ? "page" : undefined}
      >
        <span className="row">
          <span className="row-title grow thread-row-title">{thread.title}</span>
          {thread.temporary_until && <span className="tag tiny">Temporary</span>}
          <StatusText value={THREAD_STATE[thread.state]} className="tiny" />
        </span>
        <span className="muted small thread-row-detail">{thread.detail}</span>
      </Link>
    </m.li>
  );
}

/** The lead's threads, open ones in state order and then the resolved, with New chat on top. */
function ThreadList({ chat, current }: { chat: ChatThread; current: string | null }) {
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
      <Swap id={`${chat.lead.id}:${chat.threads.length === 0 ? "none" : "some"}`} className="stack">
        {chat.threads.length === 0 ? (
          <p className="muted small">No chats with {chat.lead.name} yet.</p>
        ) : (
          <ul className="thread-rows">
            <Reflow>
              {chat.threads.map((thread) => (
                <ThreadRow key={thread.id} thread={thread} current={thread.id === current} />
              ))}
            </Reflow>
          </ul>
        )}
      </Swap>
    </nav>
  );
}

/** Where a branched conversation came from, with the way back to it (spec 15.9.8). */
function BranchedFrom({ chat }: { chat: ChatThread }) {
  const from = chat.threads.find((thread) => thread.id === chat.thread?.branched_from);
  if (!from) return null;
  return (
    <Link to={chatPath(from)} className="branched-from small muted row">
      <ChevronLeft size={14} aria-hidden="true" />
      Branched from {from.title}
    </Link>
  );
}

/** The conversation's title, and a line under it when nothing is learned from it. */
function ChatTitle({ thread }: { thread: Thread | null }) {
  const quiet = thread && !thread.learning && !thread.temporary_until;
  return (
    <span className="grow stack chat-title" style={{ ["--gap" as string]: "0" }}>
      <span className="row-title">{thread?.title ?? "New chat"}</span>
      {quiet && <span className="muted tiny">Not learning from this chat</span>}
    </span>
  );
}

/** The conversation's title and its "…" menu, and on a phone the way back to where it was opened. */
function ChatHead({
  chat,
  phone,
  control,
}: {
  chat: ChatThread;
  phone: boolean;
  control: Control;
}) {
  const { thread } = chat;
  const back = useBack();
  return (
    <header className="row chat-head">
      {phone && back && (
        <button
          type="button"
          className="btn ghost icon chat-back"
          aria-label={`Back to ${back.label}`}
          onClick={back.go}
        >
          <ChevronLeft size={22} aria-hidden="true" />
        </button>
      )}
      <ChatTitle thread={thread} />
      {thread && !phone && <StatusText value={THREAD_STATE[thread.state]} className="small" />}
      {thread && !thread.temporary_until && <ChatMenu thread={thread} control={control} />}
    </header>
  );
}

/** The conversation: its title and lead, the messages, and the message box. */
function Conversation({ chat, phone }: { chat: ChatThread; phone: boolean }) {
  const navigate = useNavigate();
  const control = useChatControl(chat);
  const { lead } = chat;
  const [temporary, setTemporary] = useState(false);
  const writing = chat.thread !== null && chat.messages.some((message) => message.streaming);
  return (
    <section className="card chat stack" aria-label={`Chat with ${lead.name}`}>
      <ChatHead chat={chat} phone={phone} control={control} />
      {chat.thread?.branched_from && <BranchedFrom chat={chat} />}
      <TemporaryBanner chat={chat} control={control} />
      {!chat.thread && <PrivateSwitch checked={temporary} onChange={setTemporary} />}
      <Messages thread={chat} control={control} />
      <OnTheScreen>
        <Composer
          key={chat.thread?.id ?? NEW_CHAT}
          leadId={lead.id}
          leadName={lead.name}
          threadId={chat.thread?.id ?? null}
          onStarted={(id) => {
            setTemporary(false);
            navigate(`/chat?lead=${lead.id}&thread=${id}`, { replace: true });
          }}
          onStop={writing ? () => void control.run("/stop") : null}
          temporary={temporary}
        />
      </OnTheScreen>
    </section>
  );
}

type Tab = "chats" | "memory";

const TABS: readonly { value: Tab; label: string }[] = [
  { value: "chats", label: "Chats" },
  { value: "memory", label: "Memory" },
];

/**
 * The Chat page. `view=memory` opens the Memory tab, at the note `item` names. Otherwise `lead`
 * picks the lead and `thread` the conversation: a thread id, `new` for a new chat, or nothing.
 */
export default function Chat() {
  const [params, setParams] = useSearchParams();
  const tab: Tab = params.get("view") === "memory" ? "memory" : "chats";
  const pick = (next: Tab) => setParams(next === "memory" ? { view: "memory" } : {});
  const tabs = <Segmented label="Chat or memory" value={tab} options={TABS} onChange={pick} />;
  // Switching tabs crossfades one view into the other (decision 128).
  return (
    <Swap id={tab}>
      {tab === "memory" ? (
        <Page title="Chat">
          {tabs}
          <MemoryView focus={params.get("item")} />
        </Page>
      ) : (
        <Chats tabs={tabs} />
      )}
    </Swap>
  );
}

/** The Chats tab: the leads, their threads and the conversation. */
function Chats({ tabs }: { tabs: ReactNode }) {
  const [params, setParams] = useSearchParams();
  const phone = useLayout() === "phone";
  const leadId = params.get("lead") ?? DEFAULT_LEAD;
  const picked = params.get("thread");
  const query = useChat(leadId, picked === NEW_CHAT ? null : picked);
  const listOnly = phone && picked === null;
  return (
    <QueryState query={query}>
      {(chat) => (
        <Page title="Chat">
          {(listOnly || !phone) && tabs}
          {(listOnly || !phone) && (
            <Contacts
              leads={chat.leads}
              current={leadId}
              onPick={(id) => setParams({ lead: id })}
            />
          )}
          {phone && (
            <Swap id={listOnly ? "list" : "conversation"}>
              {listOnly ? (
                <ThreadList chat={chat} current={null} />
              ) : (
                <Conversation chat={chat} phone />
              )}
            </Swap>
          )}
          {!phone && (
            <div className="chat-layout">
              <ThreadList chat={chat} current={picked ?? NEW_CHAT} />
              <Conversation chat={chat} phone={false} />
            </div>
          )}
        </Page>
      )}
    </QueryState>
  );
}
