/** @file What speech can do on this Brain right now, and how the Owner likes it. */
import { useSettings, useSpeechOverview } from "../api/queries";
import type { Setting, SpeechOverview } from "../api/types";
import { useOpen } from "../components/BuildGate";
import type { Style } from "./reader";

/** The Owner's choices, one setting each. */
export const SPEECH = {
  voice: "speech.voice",
  speed: "speech.speed",
  aloud: "speech.answer_aloud",
  unchecked: "speech.send_unchecked",
} as const;

/** The setting with this key. */
export const useSetting = (key: string): Setting | undefined =>
  useSettings().data?.settings.find((setting) => setting.key === key);

/** The voice and speed to read with; the usual ones until the settings are known. */
export function useStyle(): Style {
  const voice = useSetting(SPEECH.voice)?.value ?? "heart";
  const speed = useSetting(SPEECH.speed)?.value ?? "normal";
  return { voice, speed } as Style;
}

/** Whether dictation and reading aloud work here; both false until known. */
export function useCanSpeak(): { dictation: boolean; reading: boolean } {
  const open = useOpen("/voice");
  const parts: SpeechOverview | undefined = useSpeechOverview(open).data;
  return {
    dictation: open && parts?.dictation.ready === true,
    reading: open && parts?.reading.ready === true,
  };
}
