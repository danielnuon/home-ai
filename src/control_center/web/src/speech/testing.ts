/** @file Stand-ins for the browser's sound and microphone, which jsdom lacks. Tests only. */
import { vi } from "vitest";

/** A sound output whose clips end when the test says so. */
export function fakeSound() {
  let started = 0;
  const live = new Set<{ onended: (() => void) | null }>();
  const finish = (source: { onended: (() => void) | null }) => {
    if (live.delete(source)) source.onended?.();
  };
  class Source {
    onended: (() => void) | null = null;
    buffer: unknown = null;
    connect() {}
    disconnect() {}
    start() {
      started += 1;
      live.add(this);
    }
    stop() {
      finish(this);
    }
  }
  const context = {
    destination: {},
    resume: () => Promise.resolve(),
    decodeAudioData: () => Promise.resolve({ length: 16_000, duration: 1 }),
    createBufferSource: () => new Source(),
    createMediaStreamSource: () => new Source(),
    createAnalyser: () => ({ fftSize: 0, getFloatTimeDomainData: () => undefined }),
  };
  // The page keeps one output for its whole life, so each test's stand-in shares one object.
  Object.assign(SHARED, context);
  vi.stubGlobal("AudioContext", function AudioContext() {
    return SHARED;
  });
  return {
    end: () => [...live].forEach(finish),
    started: () => started,
    playing: () => live.size,
  };
}

const SHARED: Record<string, unknown> = {};

/** A microphone that records one second of silence; `stopped` counts the tracks let go. */
export function fakeMicrophone(refusal?: string) {
  let stopped = 0;
  // jsdom's Blob can't be read.
  Blob.prototype.arrayBuffer ??= () => Promise.resolve(new ArrayBuffer(8));
  const stream = { getTracks: () => [{ stop: () => (stopped += 1) }] };
  const getUserMedia = () =>
    refusal
      ? Promise.reject(Object.assign(new Error(refusal), { name: refusal }))
      : Promise.resolve(stream);
  vi.stubGlobal(
    "navigator",
    Object.assign(Object.create(navigator), { mediaDevices: { getUserMedia } }),
  );
  vi.stubGlobal(
    "MediaRecorder",
    class {
      state = "inactive";
      mimeType = "audio/mp4";
      ondataavailable: ((event: { data: Blob }) => void) | null = null;
      onstop: (() => void) | null = null;
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        this.ondataavailable?.({ data: new Blob(["sound"]) });
        this.onstop?.();
      }
    },
  );
  vi.stubGlobal(
    "OfflineAudioContext",
    class {
      destination = {};
      createBufferSource() {
        return { buffer: null, connect: () => undefined, start: () => undefined };
      }
      startRendering() {
        return Promise.resolve({ getChannelData: () => new Float32Array(16_000) });
      }
    },
  );
  return { stopped: () => stopped };
}
