/**
 * @file A message sent while the lead works (decision 270). The lead uses it at once, and the line
 * under it says so and offers "Save for after": the lead then finishes what it was doing and
 * answers the message next. What is saved waits under the conversation, where it can be sent now
 * or removed.
 */
import type { ChatLater, ChatThread } from "../../api/types";
import { REFLOW } from "../../components/Reflow";
import { m } from "../../design/motion";
import type { useChatControl } from "./Message";

type Control = ReturnType<typeof useChatControl>;

/**
 * The Owner's message that cut a reply short and is being answered now, or null. Only that one
 * can be saved for after, and only where the server can hold it.
 */
export function steeringMessage(chat: ChatThread): string | null {
  const [cut, mine, reply] = chat.messages.slice(-3);
  if (!chat.later || !reply?.streaming || mine?.author !== "owner") return null;
  return cut?.author === "lead" && cut.stopped ? mine.id : null;
}

/** The line under that message. */
export function UsingNow(props: { id: string; leadName: string; control: Control }) {
  const { id, leadName, control } = props;
  return (
    <p className="chat-now muted small">
      {leadName} is using this now ·{" "}
      <button
        type="button"
        disabled={control.busy}
        onClick={() => void control.run(`/messages/${id}/later`)}
      >
        Save for after
      </button>
    </p>
  );
}

/** One message waiting for the lead to finish. */
export function LaterMessage({ item, control }: { item: ChatLater; control: Control }) {
  const act = (what: "send" | "remove") => void control.run(`/later/${item.id}/${what}`);
  return (
    <m.li className="message mine" {...REFLOW}>
      <div className="message-body stack" style={{ ["--gap" as string]: "0" }}>
        <p className="bubble waiting plain-text">{item.text}</p>
        <p className="chat-now muted small">
          Saved for after ·{" "}
          <button type="button" disabled={control.busy} onClick={() => act("send")}>
            Send now
          </button>{" "}
          ·{" "}
          <button type="button" disabled={control.busy} onClick={() => act("remove")}>
            Remove
          </button>
        </p>
      </div>
    </m.li>
  );
}
