/** @file The preview's speech: a fixed transcript, and silent clips as long as the words take. */
import type { components } from "../api/schema";
import { encodeWav, RATE, toBase64 } from "../speech/wav";

type S = components["schemas"];

const WORDS_A_SECOND = 3;

/** Both parts ready, with sample times. */
export const overview = (): S["SpeechOverview"] => ({
  dictation: { ready: true, seconds: 0.9 },
  reading: { ready: true, seconds: 1.2 },
});

/** The first paragraph as one piece of silence. */
export function speak(text: string): S["SpokenReply"] {
  const words = text.split(/\n\s*\n/)[0]?.trim() ?? "";
  if (!words) return { clips: [], texts: [], pieces: 0 };
  const seconds = words.split(/\s+/).length / WORDS_A_SECOND;
  const silence = new Float32Array(Math.ceil(seconds * RATE));
  return { clips: [toBase64(encodeWav(silence))], texts: [words], pieces: 1 };
}
