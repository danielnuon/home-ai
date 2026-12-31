/** @file Tests for speaking in Chat: the microphone, checking the words, and hearing the reply. */
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import type { ChatMessage, ChatThread } from "../../api/types";
import { stopReading } from "../../speech/reader";
import { fakeMicrophone, fakeSound } from "../../speech/testing";
import { fakeServer, renderPage } from "../../test/render";
import Chat from "../Chat";

const API = "/api/v1";

const message = (id: string, author: "owner" | "lead", text: string): ChatMessage => ({
  id,
  lead_id: "atlas",
  thread_id: "T1",
  parent_id: null,
  author,
  text,
  at: "2026-01-02T10:00:00Z",
  note: null,
  approval_id: null,
  streaming: false,
  stopped: false,
  branch: 1,
  sibling_ids: [],
  memory_used: [],
  memory_notes: [],
  steps: [],
});

const ATLAS = {
  id: "atlas",
  name: "Atlas",
  title: "",
  department: "personal",
  state: "idle",
  now: "",
};

const chat = (messages: ChatMessage[]) =>
  ({
    lead: ATLAS,
    leads: [ATLAS],
    threads: [],
    thread: { id: "T1", title: "Plants", state: "active", learning: true },
    messages,
    later: null,
    put_away: null,
  }) as unknown as ChatThread;

const BEFORE = [message("a", "owner", "Hi"), message("b", "lead", "Hello.")];
const AFTER = [...BEFORE, message("c", "owner", "Water the fern"), message("d", "lead", "Done.")];

interface Setup {
  aloud?: string;
  unchecked?: string;
  live?: boolean;
  ready?: boolean;
}

/** Opens a chat where the recording says "Water the fern" and the reply is "Done.". */
async function open({ aloud = "on", unchecked = "off", live = false, ready = true }: Setup = {}) {
  const part = { ready, seconds: 1 };
  const areas = [{ path: "/voice", name: "Voice", status: "not_built", phase: "", note: "" }];
  const settings = [
    { key: "speech.answer_aloud", value: aloud },
    { key: "speech.send_unchecked", value: unchecked },
  ];
  let messages = BEFORE;
  const sent = fakeServer({
    [`GET ${API}/build`]: () => ({ live, areas: live ? areas : [] }),
    [`GET ${API}/speech`]: () => ({ dictation: part, reading: part }),
    [`GET ${API}/settings`]: () => ({ settings, hard_limits: [] }),
    [`GET ${API}/chat/atlas`]: () => chat(messages),
    [`POST ${API}/chat/atlas`]: () => {
      messages = AFTER;
      return chat(AFTER.slice(0, 3));
    },
    [`POST ${API}/speech/transcribe`]: () => ({ text: "Water the fern" }),
    [`POST ${API}/speech/speak`]: () => ({ clips: ["AA=="], texts: ["Done."], pieces: 1 }),
  });
  renderPage(<Chat />, "/chat?lead=atlas&thread=T1");
  await screen.findByRole("textbox", { name: "Message Atlas" });
  const posts = (end: string) =>
    sent.filter(({ method, path }) => method === "POST" && path.endsWith(end));
  return { sent, posts };
}

const speak = async () => {
  await userEvent.click(await screen.findByRole("button", { name: "Speak" }));
  await userEvent.click(await screen.findByRole("button", { name: "Done" }));
};

afterEach(() => act(stopReading));

describe("speaking in Chat", () => {
  it("puts the words in the box and sends nothing until Send", async () => {
    const sound = fakeSound();
    const mic = fakeMicrophone();
    const { posts } = await open();
    await speak();
    expect(await screen.findByRole("textbox", { name: "Message Atlas" })).toHaveValue(
      "Water the fern",
    );
    expect(mic.stopped()).toBe(1);
    expect(posts("/chat/atlas")).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(sound.playing()).toBe(1));
    expect(posts("/chat/atlas")[0]?.body).toMatchObject({ text: "Water the fern" });
    expect(posts("/speak")[0]?.body).toMatchObject({ text: "Done.", voice: "heart" });
    expect(screen.getByRole("button", { name: "Stop" })).toBeInTheDocument();
  });

  it("sends at once and stays silent when the Owner chose that", async () => {
    fakeSound();
    fakeMicrophone();
    const { posts } = await open({ aloud: "off", unchecked: "on" });
    await speak();
    await waitFor(() => expect(posts("/chat/atlas")).toHaveLength(1));
    expect(await screen.findByText("Done.")).toBeInTheDocument();
    expect(posts("/speak")).toHaveLength(0);
  });

  it("answers a typed message in silence", async () => {
    fakeSound();
    fakeMicrophone();
    const { posts } = await open();
    await userEvent.type(screen.getByRole("textbox", { name: "Message Atlas" }), "Water{Enter}");
    expect(await screen.findByText("Done.")).toBeInTheDocument();
    expect(posts("/speak")).toHaveLength(0);
  });

  it("throws a cancelled recording away", async () => {
    fakeSound();
    const mic = fakeMicrophone();
    const { posts } = await open();
    await userEvent.click(await screen.findByRole("button", { name: "Speak" }));
    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("textbox", { name: "Message Atlas" })).toHaveValue("");
    expect(mic.stopped()).toBe(1);
    expect(posts("/transcribe")).toHaveLength(0);
  });

  it("says what to do when the microphone isn't allowed", async () => {
    fakeSound();
    fakeMicrophone("NotAllowedError");
    await open();
    await userEvent.click(await screen.findByRole("button", { name: "Speak" }));
    expect(await screen.findByText(/isn't allowed to use the microphone/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Message Atlas" })).toBeInTheDocument();
  });

  it("reads one reply on request", async () => {
    const sound = fakeSound();
    const { posts } = await open();
    await userEvent.click(await screen.findByRole("button", { name: "Listen" }));
    await waitFor(() => expect(sound.playing()).toBe(1));
    expect(posts("/speak")[0]?.body).toMatchObject({ text: "Hello." });
    act(() => sound.end());
    expect(await screen.findByRole("button", { name: "Listen" })).toBeInTheDocument();
  });

  it.each([{ live: true }, { ready: false }])("shows neither button when %o", async (setup) => {
    fakeSound();
    fakeMicrophone();
    const { sent } = await open(setup);
    await waitFor(() => expect(sent.some(({ path }) => path.endsWith("/build"))).toBe(true));
    await new Promise((done) => setTimeout(done, 50));
    expect(screen.queryByRole("button", { name: "Speak" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Listen" })).toBeNull();
  });
});
