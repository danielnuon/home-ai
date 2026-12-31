/** @file Try speech: say something and see the words, or hear a sentence read. `?try=` opens it. */
import { Mic, Square, Volume2 } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import type { SpeechOverview } from "../../api/types";
import { Sheet } from "../../components/Sheet";
import { Listening, useDictation } from "../../speech/Listening";
import { stopReading, useReadAloud } from "../../speech/reader";
import { useStyle } from "../../speech/useSpeech";
import { SAMPLE } from "./ReadingVoice";

const TITLES: Record<string, string> = {
  microphone: "Test the microphone",
  reading: "Hear it read",
};

/** Say something, see the words. They go nowhere. */
function Microphone({ ready }: { ready: boolean }) {
  const [words, setWords] = useState<string | null>(null);
  const dictating = useDictation(setWords);
  if (!ready) return <p>Speaking isn’t set up on this Mac yet.</p>;
  if (!dictating.possible) return <p>This browser can’t use a microphone here.</p>;
  if (dictating.stage !== "idle") {
    return (
      <div className="composer hearing">
        <Listening dictating={dictating} />
      </div>
    );
  }
  return (
    <>
      <p>{words === null ? "Say a sentence. You see the words here." : `“${words}”`}</p>
      <button type="button" className="btn primary" onClick={() => void dictating.start()}>
        <Mic size={18} aria-hidden="true" /> {words === null ? "Speak" : "Try again"}
      </button>
      <p className="muted small">The recording is turned into text here and not kept.</p>
    </>
  );
}

/** One sentence in the chosen voice. */
function Hear({ ready }: { ready: boolean }) {
  const { reading, toggle } = useReadAloud("voice:try", SAMPLE, useStyle());
  if (!ready) return <p>Reading aloud isn’t set up on this Mac yet.</p>;
  const Icon = reading ? Square : Volume2;
  return (
    <>
      <p>“{SAMPLE}”</p>
      <button type="button" className="btn primary" onClick={toggle}>
        <Icon size={18} aria-hidden="true" /> {reading ? "Stop" : "Play"}
      </button>
    </>
  );
}

/** The sheet. */
export function TrySheet({ speech }: { speech: SpeechOverview }) {
  const [params, setParams] = useSearchParams();
  const what = params.get("try") ?? "";
  const close = () => {
    stopReading();
    setParams((now) => {
      now.delete("try");
      return now;
    });
  };
  return (
    <Sheet open={what in TITLES} title={TITLES[what] ?? ""} onClose={close}>
      <div className="stack">
        {what === "microphone" && <Microphone ready={speech.dictation.ready} />}
        {what === "reading" && <Hear ready={speech.reading.ready} />}
      </div>
    </Sheet>
  );
}
