/**
 * @file A conversation's privacy (spec 15.9.6). Before the first message, the Private switch makes
 * the new chat temporary: no memory is read or written, it is left out of search and of Work, and
 * its transcript is deleted after 24 hours unless the Owner keeps it. In a temporary chat a banner
 * says so, with "Keep this chat". In any other thread the "…" menu turns learning off and on: off,
 * nothing is learned from the chat, though it still reads memory and "remember" still works.
 */
import { Brain, EyeOff } from "lucide-react";
import type { ChatThread, Thread } from "../../api/types";
import { Switch } from "../../components/Controls";
import { useMoreMenu, type MoreAction } from "../../components/MoreMenu";
import { timeLeft } from "../../design/time";
import type { useChatControl } from "./Message";

type Control = ReturnType<typeof useChatControl>;

/** The Private switch on a new chat, before its first message. */
export function PrivateSwitch(props: { checked: boolean; onChange: (next: boolean) => void }) {
  return (
    <div className="chat-privacy row">
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="small row-title">Private</span>
        <span className="tiny muted">
          Temporary chat: no memory, not searchable, deleted after 24 hours.
        </span>
      </span>
      <Switch checked={props.checked} label="Private" onChange={props.onChange} />
    </div>
  );
}

/** The banner of a temporary chat, with the way to keep it; nothing in any other chat. */
export function TemporaryBanner({ chat, control }: { chat: ChatThread; control: Control }) {
  const until = chat.thread?.temporary_until;
  if (!until) return null;
  return (
    <div className="chat-privacy temporary row" role="status">
      <EyeOff size={16} aria-hidden="true" />
      <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
        <span className="small row-title">Temporary chat · {timeLeft(until)}</span>
        <span className="tiny muted">
          No memory is read or written, and it isn't searchable. Approvals still apply.
        </span>
      </span>
      <button
        type="button"
        className="btn compact"
        disabled={control.busy}
        onClick={() => void control.run("/keep")}
      >
        Keep this chat
      </button>
    </div>
  );
}

/**
 * An open chat's "…" menu: `actions` for the chat as a whole, and whether anything may be learned
 * from it, which a temporary chat never allows.
 */
export function ChatMenu(props: { thread: Thread; control: Control; actions: MoreAction[] }) {
  const { thread, control, actions } = props;
  const learning = thread.learning;
  const learn: MoreAction = {
    label: learning ? "Don't learn from this chat" : "Learn from this chat",
    icon: learning ? EyeOff : Brain,
    onSelect: () => void control.run("/learning", { learning: !learning }, "PUT"),
  };
  const items = thread.temporary_until ? actions : [learn, ...actions];
  const { button, menu } = useMoreMenu(items, thread.title);
  if (items.length === 0) return null;
  return (
    <>
      {button}
      {menu}
    </>
  );
}
