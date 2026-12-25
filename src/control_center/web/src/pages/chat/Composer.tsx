/**
 * @file The message box (decision 270): one slim pill that grows with what is typed, with at most
 * one button at its end. Empty, there is none; with words in it, Send; while a reply is being
 * written and nothing is typed, Stop. A soft glow around the pill says the lead is working.
 *
 * On a phone the open chat has the bottom of the screen to itself: the tab bar, the search field
 * and Wayfinder step away (shell.css), and the header's back arrow leads to where they are.
 */
import { useQueryClient } from "@tanstack/react-query";
import { ArrowUp, Square } from "lucide-react";
import {
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { useAction } from "../../api/actions";
import { send } from "../../api/client";
import type { ChatThread } from "../../api/types";
import { AnimatePresence, FADE, m } from "../../design/motion";
import { useLayout } from "../../design/useLayout";

interface ComposerProps {
  leadId: string;
  leadName: string;
  /** The thread the message continues, or null to start one. */
  threadId: string | null;
  /** Called with the new thread's id after the first message of a new chat. */
  onStarted: (threadId: string) => void;
  /** Set while a reply is being written: stops it (spec 15.9.8). */
  onStop: (() => void) | null;
  /** Whether a new chat starts as a temporary chat (spec 15.9.6). */
  temporary?: boolean;
}

/**
 * On a phone the message box is fixed to the screen. It is drawn into the app frame rather than
 * inside the page, because the page rises in with a transform, and a fixed box inside a
 * transformed one is fixed to that box instead.
 */
export function OnTheScreen({ children }: { children: ReactNode }) {
  const frame = useLayout() === "phone" ? document.querySelector(".shell") : null;
  return frame ? createPortal(children, frame) : children;
}

/**
 * Grows the field to fit its text, up to the CSS maximum, and tells the frame how tall the pill
 * is, so the page always ends clear of it.
 */
function useGrow(text: string) {
  const field = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const box = field.current;
    if (!box) return;
    box.style.height = "auto";
    box.style.height = `${box.scrollHeight}px`;
    const pill = box.closest<HTMLElement>(".composer");
    const frame = box.closest<HTMLElement>(".shell");
    if (pill) frame?.style.setProperty("--composer-height", `${pill.offsetHeight}px`);
    return () => void frame?.style.removeProperty("--composer-height");
  }, [text]);
  return field;
}

/** On a touch screen Return starts a new line, as in a messaging app; the arrow sends. */
const touchScreen = () => window.matchMedia?.("(pointer: coarse)").matches ?? false;

/** Enter sends and Shift+Enter starts a new line, except on a touch screen or mid-composition. */
function sendOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
  if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
  if (touchScreen()) return;
  event.preventDefault();
  event.currentTarget.form?.requestSubmit();
}

const BUTTON = {
  initial: { opacity: 0, scale: 0.8 },
  animate: { opacity: 1, scale: 1 },
  exit: FADE,
  transition: { duration: 0.16 },
} as const;

/** The pill's one button: Send, Stop, or nothing. */
function EndButton(props: { typed: boolean; busy: boolean; onStop: (() => void) | null }) {
  const { typed, busy, onStop } = props;
  return (
    <span className="composer-end">
      <AnimatePresence initial={false}>
        {typed && (
          <m.button
            key="send"
            type="submit"
            className="btn primary send"
            aria-label="Send"
            disabled={busy}
            {...BUTTON}
          >
            <ArrowUp size={20} aria-hidden="true" />
          </m.button>
        )}
        {!typed && onStop && (
          <m.button
            key="stop"
            type="button"
            className="btn send stop"
            aria-label="Stop"
            onClick={onStop}
            {...BUTTON}
          >
            <Square size={13} fill="currentColor" aria-hidden="true" />
          </m.button>
        )}
      </AnimatePresence>
    </span>
  );
}

/** The message box. */
export function Composer(props: ComposerProps) {
  const { leadId, leadName, threadId, onStarted, onStop, temporary } = props;
  const [text, setText] = useState("");
  const field = useGrow(text);
  const client = useQueryClient();
  const post = useAction<ChatThread>({ refresh: ["chat"] });
  const typed = text.trim() !== "";
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!typed || post.busy) return;
    const body = { text: text.trim(), thread_id: threadId, temporary: temporary === true };
    const sent = await post.run(() => send<ChatThread>("POST", `/chat/${leadId}`, body));
    if (!sent) return;
    // Words typed while the message was on its way stay in the box.
    setText((now) => (now === text ? "" : now));
    if (threadId === null && sent.thread) {
      client.setQueryData(["chat", leadId, sent.thread.id], sent);
      onStarted(sent.thread.id);
    }
  };
  return (
    <form className="composer" data-working={onStop ? "" : undefined} onSubmit={submit}>
      <textarea
        ref={field}
        rows={1}
        aria-label={`Message ${leadName}`}
        placeholder={`Message ${leadName}`}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={sendOnEnter}
      />
      <EndButton typed={typed} busy={post.busy} onStop={onStop} />
    </form>
  );
}
