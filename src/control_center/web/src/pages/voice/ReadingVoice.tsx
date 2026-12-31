/** @file Which voice reads replies, and how fast. Play tries a voice without choosing it. */
import { Check, Pause, Play } from "lucide-react";
import { useChangeSetting } from "../../api/settings";
import type { Setting, SpeakRequest } from "../../api/types";
import { Segmented } from "../../components/Controls";
import { Section } from "../../components/Page";
import { useReadAloud, type Style } from "../../speech/reader";
import { SPEECH, useSetting, useStyle } from "../../speech/useSpeech";

type VoiceId = NonNullable<SpeakRequest["voice"]>;

const VOICES: readonly { id: VoiceId; name: string; about: string }[] = [
  { id: "heart", name: "Heart", about: "Warm, American" },
  { id: "bella", name: "Bella", about: "Bright, American" },
  { id: "michael", name: "Michael", about: "Low, American" },
  { id: "george", name: "George", about: "Calm, British" },
];
const SPEEDS = [
  { value: "slower", label: "Slower" },
  { value: "normal", label: "Normal" },
  { value: "faster", label: "Faster" },
] as const;
/** What a voice says when it is tried. */
export const SAMPLE = "Your brief has three things today.";

interface VoiceRowProps {
  voice: (typeof VOICES)[number];
  style: Style;
  ready: boolean;
  onPick: () => void;
}

/** One voice: play it, or tap its name to use it. */
function VoiceRow({ voice, style, ready, onPick }: VoiceRowProps) {
  const id = `voice:${voice.id}`;
  const { reading, toggle } = useReadAloud(id, SAMPLE, { voice: voice.id, speed: style.speed });
  const used = style.voice === voice.id;
  const Icon = reading ? Pause : Play;
  return (
    <div className="list-row">
      <button
        type="button"
        className={`btn icon ${reading ? "primary" : ""}`}
        aria-label={reading ? `Stop ${voice.name}` : `Play ${voice.name}`}
        disabled={!ready}
        onClick={toggle}
      >
        <Icon size={16} aria-hidden="true" />
      </button>
      <button type="button" className="voice-pick grow" aria-pressed={used} onClick={onPick}>
        <span className="grow stack" style={{ ["--gap" as string]: "2px" }}>
          <span className="row-title">{voice.name}</span>
          <span className="muted small">{reading ? `“${SAMPLE}”` : voice.about}</span>
        </span>
        {used && <Check size={18} className="status-healthy" aria-hidden="true" />}
      </button>
    </div>
  );
}

/** The voices and the speed, once their settings are known. */
export function ReadingVoice({ ready }: { ready: boolean }) {
  const voice = useSetting(SPEECH.voice);
  const speed = useSetting(SPEECH.speed);
  if (!voice || !speed) return null;
  return <Choices voice={voice} speed={speed} ready={ready} />;
}

/** The two choices. */
function Choices({ voice, speed, ready }: { voice: Setting; speed: Setting; ready: boolean }) {
  const style = useStyle();
  const pickVoice = useChangeSetting(voice);
  const pickSpeed = useChangeSetting(speed);
  return (
    <Section title="Reading voice">
      <div className="list">
        {VOICES.map((item) => (
          <VoiceRow
            key={item.id}
            voice={item}
            style={style}
            ready={ready}
            onPick={() => item.id !== style.voice && void pickVoice.change(item.id)}
          />
        ))}
      </div>
      <div className="card row wrap">
        <span className="grow row-title">Speed</span>
        <Segmented
          label="Speed"
          value={style.speed ?? "normal"}
          options={SPEEDS}
          onChange={(value) => void pickSpeed.change(value)}
        />
      </div>
    </Section>
  );
}
