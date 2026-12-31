/**
 * @file Records the microphone. The browser records in its own format; when the Owner finishes,
 * the sound becomes a small WAV file in memory. Nothing is stored, and the microphone is let go
 * as soon as the recording ends or is cancelled.
 */
import { ApiError } from "../api/client";
import { unlock } from "./sound";
import { encodeWav, RATE, toBase64 } from "./wav";

/** Longest recording in seconds, a little under the server's own limit of 120. */
export const LONGEST_S = 115;

/** A recording under way. */
export interface Recording {
  /** How loud it is right now, 0 to 1. */
  level: () => number;
  /** Ends it and gives the WAV file in base64. */
  finish: () => Promise<string>;
  /** Ends it and throws it away. */
  cancel: () => void;
}

/** Whether this browser can record at all; it can't on a page without a secure address. */
export const canRecord = (): boolean =>
  typeof MediaRecorder !== "undefined" && navigator.mediaDevices?.getUserMedia !== undefined;

/** Why the microphone didn't open, in words that say what to do. */
function refused(error: unknown): ApiError {
  const name = error instanceof Error ? error.name : "";
  const reason =
    name === "NotAllowedError"
      ? "Brain isn't allowed to use the microphone. Allow it in your browser's settings."
      : name === "NotFoundError"
        ? "No microphone was found."
        : "The microphone didn't start. Try again.";
  return new ApiError(0, "microphone", reason);
}

/** Loudness of the newest moment of sound. */
function meter(context: AudioContext, stream: MediaStream) {
  const source = context.createMediaStreamSource(stream);
  const analyser = context.createAnalyser();
  analyser.fftSize = 512;
  source.connect(analyser);
  const moment = new Float32Array(analyser.fftSize);
  return {
    level: () => {
      analyser.getFloatTimeDomainData(moment);
      const power = moment.reduce((sum, sample) => sum + sample * sample, 0) / moment.length;
      return Math.min(1, Math.sqrt(power) * 6);
    },
    close: () => source.disconnect(),
  };
}

/** The recorded sound as one channel at the rate the server reads, in a WAV file. */
async function toWav(context: AudioContext, sound: Blob): Promise<string> {
  const heard = await context.decodeAudioData(await sound.arrayBuffer()).catch(() => null);
  if (!heard?.length) throw new ApiError(0, "microphone", "Nothing was recorded. Try again.");
  const seconds = Math.min(heard.duration, LONGEST_S + 2);
  const mono = new OfflineAudioContext(1, Math.ceil(seconds * RATE), RATE);
  const source = mono.createBufferSource();
  source.buffer = heard;
  source.connect(mono.destination);
  source.start();
  return toBase64(encodeWav((await mono.startRendering()).getChannelData(0)));
}

/** Opens the microphone and starts. Call it inside the tap. */
export async function record(): Promise<Recording> {
  const context = unlock();
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true }).catch((error) => {
    throw refused(error);
  });
  const loudness = meter(context, stream);
  const recorder = new MediaRecorder(stream);
  const parts: Blob[] = [];
  recorder.ondataavailable = ({ data }) => parts.push(data);
  const ended = new Promise<void>((resolve) => {
    recorder.onstop = () => resolve();
  });
  recorder.start();
  const end = () => {
    if (recorder.state !== "inactive") recorder.stop();
    stream.getTracks().forEach((track) => track.stop());
    loudness.close();
  };
  return {
    level: loudness.level,
    cancel: end,
    finish: async () => {
      end();
      await ended;
      return toWav(context, new Blob(parts, { type: recorder.mimeType }));
    },
  };
}
