/**
 * @file Reads one text aloud at a time, piece by piece, wherever the button was: starting another
 * stops the one before. The next piece is asked for while this one plays, so there is no gap.
 */
import { useSyncExternalStore } from "react";
import { useAction } from "../api/actions";
import { send } from "../api/client";
import type { SpeakRequest, SpokenReply } from "../api/types";
import { play, unlock, type Playing } from "./sound";

/** The voice and speed to read with. */
export type Style = Pick<SpeakRequest, "voice" | "speed">;

/** What is being read: whose text, and the words sounding right now ("" while waiting). */
interface Reading {
  id: string;
  words: string;
}

/** The longest text the server takes. */
const LONGEST = 20_000;

let reading: Reading | null = null;
let playing: Playing | null = null;
/** Goes up at every start and stop, so that a reading that was replaced knows to end. */
let turn = 0;
const listeners = new Set<() => void>();

function show(next: Reading | null) {
  reading = next;
  listeners.forEach((tell) => tell());
}

/** Stops whatever is being read. */
export function stopReading(): void {
  turn += 1;
  playing?.stop();
  playing = null;
  if (reading) show(null);
}

/** Plays one piece and lights its words. False once this reading was stopped or replaced. */
async function sayPiece(mine: number, id: string, said: SpokenReply): Promise<boolean> {
  const clip = said.clips[0];
  if (!clip || mine !== turn) return false;
  const sound = await play(clip);
  if (mine !== turn) {
    sound.stop();
    return false;
  }
  playing = sound;
  show({ id, words: said.texts?.[0] ?? "" });
  await sound.done;
  return mine === turn;
}

/** Says every piece in order, asking for the next one while this one plays. */
async function sayAll(mine: number, id: string, ask: (piece: number) => Promise<SpokenReply>) {
  let next: Promise<SpokenReply> | null = ask(0);
  for (let piece = 1; next; piece += 1) {
    const said: SpokenReply = await next;
    next = mine === turn && piece < (said.pieces ?? 0) ? ask(piece) : null;
    // Its failure is handled when its turn comes, or not at all once reading was stopped.
    next?.catch(() => undefined);
    if (!(await sayPiece(mine, id, said))) return;
  }
}

/**
 * Reads `text` aloud and settles when it ends or is stopped.
 *
 * @param id - Whose text it is, for the button that shows Stop.
 * @throws ApiError when the server can't read it.
 */
export async function readAloud(id: string, text: string, style: Style): Promise<true> {
  unlock();
  stopReading();
  const mine = turn;
  show({ id, words: "" });
  try {
    await sayAll(mine, id, (piece) =>
      send("POST", "/speech/speak", { text: text.slice(0, LONGEST), piece, ...style }),
    );
  } finally {
    if (mine === turn) {
      playing = null;
      show(null);
    }
  }
  return true;
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => void listeners.delete(listener);
};

/** The words being read for `id`, "" while waiting for sound, or null when it isn't being read. */
export const useReading = (id: string): string | null =>
  useSyncExternalStore(subscribe, () => (reading?.id === id ? reading.words : null));

/** A button's view of one text: whether it is being read, and the tap that starts or stops it. */
export function useReadAloud(id: string, text: string, style: Style) {
  const reading = useReading(id) !== null;
  const { run } = useAction<true>();
  const toggle = () => (reading ? stopReading() : void run(() => readAloud(id, text, style)));
  return { reading, toggle };
}
