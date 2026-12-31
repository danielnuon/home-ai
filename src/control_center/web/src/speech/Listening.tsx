/**
 * @file The bar shown while the microphone is on: cancel, the sound as it comes in, how long, and
 * done. Used in the message box and by the microphone test.
 */
import { Check, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useAction } from "../api/actions";
import { send } from "../api/client";
import type { Transcript } from "../api/types";
import { stopReading } from "./reader";
import { canRecord, LONGEST_S, record, type Recording } from "./recorder";

const TICK_MS = 100;
const BARS = 34;

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${`${Math.floor(seconds % 60)}`.padStart(2, "0")}`;

/** What `useDictation` is doing: nothing, listening, or turning the sound into words. */
type Stage = "idle" | "listening" | "writing";

/**
 * Records and turns speech into words.
 *
 * @param onWords - Gets the words. It is never called for a cancelled or silent recording.
 */
export function useDictation(onWords: (text: string) => void) {
  const [stage, setStage] = useState<Stage>("idle");
  const recording = useRef<Recording | null>(null);
  const gone = useRef(false);
  const { run } = useAction<unknown>();

  const drop = () => {
    recording.current?.cancel();
    recording.current = null;
  };
  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      drop();
    };
  }, []);

  const start = async () => {
    stopReading();
    const opened = await run(record);
    if (!opened) return;
    recording.current = opened as Recording;
    // The Owner may have left while the browser asked for permission.
    if (gone.current) drop();
    else setStage("listening");
  };
  const cancel = () => {
    drop();
    setStage("idle");
  };
  const finish = async () => {
    const current = recording.current;
    if (!current) return;
    recording.current = null;
    setStage("writing");
    const heard = (await run(async () =>
      send<Transcript>("POST", "/speech/transcribe", { audio_base64: await current.finish() }),
    )) as Transcript | null;
    if (gone.current) return;
    setStage("idle");
    if (heard?.text.trim()) onWords(heard.text.trim());
  };
  const level = () => recording.current?.level() ?? 0;
  return { stage, start, cancel, finish, level, possible: canRecord() };
}

export type Dictating = ReturnType<typeof useDictation>;

/** The last few seconds of loudness, and how long it has been listening. */
function useLevels({ stage, level, finish }: Dictating) {
  const [levels, setLevels] = useState<number[]>([]);
  const latest = useRef({ level, finish });
  useEffect(() => {
    latest.current = { level, finish };
  });
  const listening = stage === "listening";
  useEffect(() => {
    if (!listening) return;
    const timer = window.setInterval(
      () => setLevels((before) => [...before, latest.current.level()]),
      TICK_MS,
    );
    return () => window.clearInterval(timer);
  }, [listening]);
  const seconds = (levels.length * TICK_MS) / 1000;
  const full = listening && seconds >= LONGEST_S;
  useEffect(() => {
    if (full) void latest.current.finish();
  }, [full]);
  return { bars: levels.slice(-BARS), seconds };
}

/** The bar. */
export function Listening({ dictating }: { dictating: Dictating }) {
  const { bars, seconds } = useLevels(dictating);
  const writing = dictating.stage === "writing";
  return (
    <>
      <button
        type="button"
        className="btn ghost icon"
        aria-label="Cancel"
        disabled={writing}
        onClick={dictating.cancel}
      >
        <X size={20} aria-hidden="true" />
      </button>
      <span className="grow row listening" role="status">
        <span className="visually-hidden">{writing ? "Writing it down" : "Listening"}</span>
        {writing ? (
          <span className="muted" aria-hidden="true">
            Writing it down…
          </span>
        ) : (
          <span className="wave" aria-hidden="true">
            {bars.map((loud, index) => (
              <i key={index} style={{ height: `${3 + loud * 21}px` }} />
            ))}
          </span>
        )}
      </span>
      {!writing && <span className="mono small">{clock(seconds)}</span>}
      <button
        type="button"
        className="btn primary send"
        aria-label="Done"
        disabled={writing}
        onClick={() => void dictating.finish()}
      >
        <Check size={20} aria-hidden="true" />
      </button>
    </>
  );
}
