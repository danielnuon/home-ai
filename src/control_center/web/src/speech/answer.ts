/**
 * @file Answers a spoken message out loud: once the reply to it is finished, it is read. Leaving
 * the conversation stops the reading and forgets that an answer was wanted.
 */
import { useEffect } from "react";
import { useAction } from "../api/actions";
import type { ChatMessage, ChatThread } from "../api/types";
import { readAloud, stopReading } from "./reader";
import { useStyle } from "./useSpeech";

/** The spoken message whose reply is to be read, if any. */
let wanted: string | null = null;

/** Asks for the reply to the newest message of `chat` to be read once it is finished. */
export function answerAloud(chat: ChatThread): void {
  wanted = chat.messages.findLast(({ author }) => author === "owner")?.id ?? null;
}

/** The finished reply to `message`, or undefined while there is none. */
export function replyTo(messages: ChatMessage[], message: string): ChatMessage | undefined {
  const asked = messages.findIndex(({ id }) => id === message);
  if (asked < 0) return undefined;
  const reply = messages.slice(asked + 1).find(({ author }) => author === "lead");
  return reply && !reply.streaming && !reply.stopped && reply.text ? reply : undefined;
}

/** Reads the wanted reply when it is there. */
export function useAnswerAloud({ messages, thread }: ChatThread) {
  const open = thread?.id ?? null;
  const style = useStyle();
  const { run } = useAction<true>();
  useEffect(() => {
    const reply = wanted === null ? undefined : replyTo(messages, wanted);
    if (!reply) return;
    wanted = null;
    void run(() => readAloud(reply.id, reply.text, style));
  });
  useEffect(
    () => () => {
      // A new chat gets its id with the first message, and its answer is still wanted.
      if (open === null) return;
      wanted = null;
      stopReading();
    },
    [open],
  );
}
