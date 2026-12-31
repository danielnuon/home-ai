/** @file Tests for the speech building blocks: the WAV file, the lit words and reading in turn. */
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ChatMessage } from "../api/types";
import { fakeServer } from "../test/render";
import { replyTo } from "./answer";
import { findWords } from "./lit";
import { readAloud, stopReading, useReading } from "./reader";
import { fakeSound } from "./testing";
import { encodeWav, toBase64 } from "./wav";

const STYLE = { voice: "heart", speed: "normal" } as const;
const SPEAK = "POST /api/v1/speech/speak";

afterEach(() => act(stopReading));

describe("the recording", () => {
  it("is plain 16-bit mono WAV, with loud samples cut to the limit", () => {
    const file = new DataView(encodeWav(new Float32Array([0, 1, -2])).buffer);
    const word = (at: number) =>
      String.fromCharCode(...[0, 1, 2, 3].map((step) => file.getUint8(at + step)));
    expect([word(0), word(8), word(36)]).toEqual(["RIFF", "WAVE", "data"]);
    expect(file.getUint32(4, true) + 8).toBe(file.byteLength);
    expect([file.getUint16(20, true), file.getUint16(22, true)]).toEqual([1, 1]);
    expect([file.getUint32(24, true), file.getUint32(28, true)]).toEqual([16_000, 32_000]);
    expect(file.getUint32(40, true)).toBe(6);
    expect([44, 46, 48].map((at) => file.getInt16(at, true))).toEqual([0, 32_767, -32_767]);
  });

  it("is sent whole however long it is", () => {
    const bytes = new Uint8Array(70_000).map((_, index) => index % 251);
    expect(Uint8Array.from(atob(toBase64(bytes)), (char) => char.charCodeAt(0))).toEqual(bytes);
  });
});

describe("the words being read", () => {
  const reply = document.createElement("div");
  reply.innerHTML = "<p>Two <strong>things</strong>, done.</p><ol><li>Pay İzmir’s bill</li></ol>";

  it("are found across formatting", () => {
    expect(findWords(reply, "Two things, done.")?.toString()).toBe("Two things, done");
    expect(findWords(reply, "pay İzmir's bill")?.toString()).toBe("Pay İzmir’s bill");
  });

  it("light nothing when they aren't there", () => {
    expect(findWords(reply, "Three things")).toBeNull();
    expect(findWords(reply, "…")).toBeNull();
  });
});

describe("reading aloud", () => {
  const pieces = (words: string[]) => ({
    [SPEAK]: ({ body }: { body: unknown }) => {
      const { piece } = body as { piece: number };
      return { clips: [btoa(words[piece] ?? "")], texts: [words[piece]], pieces: words.length };
    },
  });

  it("says each piece in order, showing its words, then ends", async () => {
    const sound = fakeSound();
    const sent = fakeServer(pieces(["One.", "Two."]));
    const { result } = renderHook(() => useReading("m1"));
    let done: Promise<true> | undefined;
    act(() => void (done = readAloud("m1", "One.\n\nTwo.", STYLE)));
    expect(result.current).toBe("");
    await waitFor(() => expect(result.current).toBe("One."));
    act(() => sound.end());
    await waitFor(() => expect(result.current).toBe("Two."));
    act(() => sound.end());
    await act(async () => void (await done));
    expect(result.current).toBeNull();
    const asked = sent.filter(({ method }) => method === "POST").map(({ body }) => body);
    expect(asked).toEqual([0, 1].map((piece) => ({ text: "One.\n\nTwo.", piece, ...STYLE })));
  });

  it("stops at once, and a second text replaces the first", async () => {
    const sound = fakeSound();
    fakeServer(pieces(["One.", "Two."]));
    const first = renderHook(() => useReading("m1"));
    const second = renderHook(() => useReading("m2"));
    act(() => void readAloud("m1", "One.", STYLE));
    await waitFor(() => expect(first.result.current).toBe("One."));
    act(() => void readAloud("m2", "Other.", STYLE));
    expect(first.result.current).toBeNull();
    await waitFor(() => expect(second.result.current).toBe("One."));
    expect(sound.started()).toBe(2);
    act(stopReading);
    expect(second.result.current).toBeNull();
    expect(sound.playing()).toBe(0);
  });

  it("ends with nothing to say, and lets a refusal through", async () => {
    fakeSound();
    fakeServer({ [SPEAK]: () => ({ clips: [], texts: [], pieces: 0 }) });
    await expect(readAloud("m1", "—", STYLE)).resolves.toBe(true);
    fakeServer({ [SPEAK]: () => ({ status: 409, body: { error: "conflict", reason: "Busy" } }) });
    const { result } = renderHook(() => useReading("m1"));
    await act(async () => {
      await expect(readAloud("m1", "Hi", STYLE)).rejects.toMatchObject({ reason: "Busy" });
    });
    expect(result.current).toBeNull();
  });
});

describe("the answer to a spoken message", () => {
  const message = (id: string, author: string, over = {}) =>
    ({ id, author, text: "Hi", streaming: false, stopped: false, ...over }) as ChatMessage;

  it("is the finished reply right after it", () => {
    const asked = [message("a", "lead"), message("b", "owner")];
    expect(replyTo(asked, "b")).toBeUndefined();
    expect(replyTo([...asked, message("c", "lead", { streaming: true })], "b")).toBeUndefined();
    expect(replyTo([...asked, message("c", "lead", { stopped: true })], "b")).toBeUndefined();
    expect(replyTo([...asked, message("c", "lead")], "b")?.id).toBe("c");
    expect(replyTo([...asked, message("c", "lead")], "gone")).toBeUndefined();
  });
});

vi.setConfig({ testTimeout: 10_000 });
