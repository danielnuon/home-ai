/**
 * @file The page's one sound output. Browsers let a page make sound only after a tap, so every tap
 * that may lead to sound calls `unlock` first; the output then stays usable for a later reply.
 */
let output: AudioContext | null = null;

/** The sound output, made on first use. Call it inside the tap that starts something. */
export function unlock(): AudioContext {
  output ??= new AudioContext();
  void output.resume();
  return output;
}

/** The bytes of a base64 string. */
function fromBase64(text: string): ArrayBuffer {
  const bytes = Uint8Array.from(atob(text), (char) => char.charCodeAt(0));
  return bytes.buffer;
}

/** A clip that is playing: `done` settles when it ends or is stopped. */
export interface Playing {
  done: Promise<void>;
  stop: () => void;
}

/** Plays one WAV clip, given in base64. */
export async function play(clip: string): Promise<Playing> {
  const context = unlock();
  const source = context.createBufferSource();
  source.buffer = await context.decodeAudioData(fromBase64(clip));
  source.connect(context.destination);
  const done = new Promise<void>((resolve) => {
    source.onended = () => resolve();
  });
  source.start();
  return { done, stop: () => source.stop() };
}
