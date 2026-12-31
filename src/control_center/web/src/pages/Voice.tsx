/**
 * @file Voice: speaking to Brain and hearing replies, all on this Mac (spec v2 14). What works
 * right now, which voice reads and how fast, and how Chat uses it. Approval calls, which read a
 * request over the phone, are their own part below.
 */
import { useSpeechOverview } from "../api/queries";
import { useOpen } from "../components/BuildGate";
import { NumberTiles } from "../components/NumberTiles";
import { Page } from "../components/Page";
import { QueryState } from "../components/QueryState";
import type { SpeechOverview } from "../api/types";
import { ApprovalCalls } from "./voice/Calls";
import { InChat } from "./voice/InChat";
import { ReadingVoice } from "./voice/ReadingVoice";
import { TrySheet } from "./voice/TrySheet";

const seconds = (value: number | null) =>
  value === null ? { value: "–" } : { value: value.toFixed(1), unit: "s" };
const onOff = (ready: boolean) => ({
  value: ready ? "On" : "Off",
  tone: ready ? "status-healthy" : "muted",
});

/** What works right now; each tile opens a way to try it. */
function RightNow({ speech }: { speech: SpeechOverview }) {
  const [mic, read] = ["/voice?try=microphone", "/voice?try=reading"];
  return (
    <nav className="card jobs-numbers" aria-label="At a glance">
      <NumberTiles
        name="Right now"
        cells={[
          { to: mic, label: "Mic", ...onOff(speech.dictation.ready) },
          { to: mic, label: "To text", ...seconds(speech.dictation.seconds) },
          { to: read, label: "Reading", ...onOff(speech.reading.ready) },
          { to: read, label: "To speak", ...seconds(speech.reading.seconds) },
        ]}
      />
    </nav>
  );
}

/** The Voice page. */
export default function Voice() {
  const speech = useSpeechOverview();
  const calls = useOpen("/voice-calls");
  return (
    <Page title="Voice" subtitle="Speak to Brain and hear replies. Nothing leaves this Mac.">
      <QueryState query={speech}>
        {(now) => (
          <>
            <RightNow speech={now} />
            <div className="media-columns">
              <ReadingVoice ready={now.reading.ready} />
              <InChat />
            </div>
            <TrySheet speech={now} />
          </>
        )}
      </QueryState>
      {calls && <ApprovalCalls />}
    </Page>
  );
}
