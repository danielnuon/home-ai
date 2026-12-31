/** @file Tests for the Voice page: what works, picking and trying a voice, and the microphone test. */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import type { Setting } from "../api/types";
import { stopReading } from "../speech/reader";
import { fakeMicrophone, fakeSound } from "../speech/testing";
import { fakeServer, renderPage } from "../test/render";
import Voice from "./Voice";

const setting = (key: string, value: string, choices: string[]): Setting => ({
  key: `speech.${key}`,
  label: key,
  note: "",
  category: "Voice",
  kind: "choice",
  value,
  default: value,
  choices,
  on_is_loosening: false,
  ceiling: null,
  owner_page: "voice",
  cost_note: "",
  history: [],
});

const SETTINGS = [
  setting("voice", "heart", ["heart", "bella", "michael", "george"]),
  setting("speed", "normal", ["slower", "normal", "faster"]),
  setting("answer_aloud", "on", ["off", "on"]),
  setting("send_unchecked", "off", ["off", "on"]),
];
const READY = { ready: true, seconds: 0.94 };
/** The installed Brain with speech open and approval calls still closed. */
const BUILD = {
  live: true,
  areas: [
    { path: "/voice", name: "Voice", status: "built", phase: "", note: "" },
    { path: "/voice-calls", name: "Approval calls", status: "not_built", phase: "", note: "" },
  ],
};

function open(at = "/voice", speech = { dictation: READY, reading: READY }, more = {}) {
  const sent = fakeServer({
    "GET /api/v1/build": () => BUILD,
    "GET /api/v1/speech": () => speech,
    "GET /api/v1/settings": () => ({ settings: SETTINGS, hard_limits: [] }),
    "POST /api/v1/speech/speak": () => ({ clips: ["AA=="], texts: ["Your brief"], pieces: 1 }),
    ...more,
  });
  renderPage(<Voice />, at);
  return sent;
}

const wrote = (sent: ReturnType<typeof open>) => sent.filter(({ method }) => method !== "GET");

afterEach(() => act(stopReading));

describe("Voice", () => {
  it("says what works and how long it took", async () => {
    open("/voice", { dictation: { ready: false, seconds: null } as never, reading: READY });
    const glance = await screen.findByRole("navigation", { name: "At a glance" });
    const names = within(glance)
      .getAllByRole("link")
      .map((tile) => tile.textContent);
    expect(names).toEqual(["Off Mic", "– To text", "On Reading", "0.9 s To speak"]);
  });

  it("leaves approval calls out until they are built", async () => {
    const sent = open();
    await screen.findByRole("heading", { name: "Reading voice" });
    await waitFor(() => expect(sent.some(({ path }) => path.endsWith("/build"))).toBe(true));
    expect(screen.queryByRole("heading", { name: "Approval calls" })).toBeNull();
    expect(sent.some(({ path }) => path === "/api/v1/voice")).toBe(false);
  });

  it("tries a voice without choosing it, and stops it", async () => {
    const sound = fakeSound();
    const sent = open();
    await userEvent.click(await screen.findByRole("button", { name: "Play Bella" }));
    await waitFor(() => expect(sound.playing()).toBe(1));
    expect(wrote(sent).map(({ path, body }) => [path, body])).toEqual([
      [
        "/api/v1/speech/speak",
        { text: "Your brief has three things today.", piece: 0, voice: "bella", speed: "normal" },
      ],
    ]);
    await userEvent.click(screen.getByRole("button", { name: "Stop Bella" }));
    expect(sound.playing()).toBe(0);
  });

  it("changes the voice and the speed", async () => {
    const put = (key: string) => `PUT /api/v1/settings/speech.${key}`;
    const sent = open("/voice", undefined, {
      [put("voice")]: () => SETTINGS[0],
      [put("speed")]: () => SETTINGS[1],
    });
    expect(await screen.findByRole("button", { name: /^Heart/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await userEvent.click(screen.getByRole("button", { name: /^George/ }));
    await userEvent.click(screen.getByRole("button", { name: "Faster" }));
    await waitFor(() =>
      expect(wrote(sent).map(({ body }) => body)).toEqual([
        { value: "george" },
        { value: "faster" },
      ]),
    );
  });

  it("tests the microphone and lets it go", async () => {
    fakeSound();
    const mic = fakeMicrophone();
    open("/voice?try=microphone", undefined, {
      "POST /api/v1/speech/transcribe": () => ({ text: " Hello there " }),
    });
    const sheet = await screen.findByRole("dialog", { name: "Test the microphone" });
    await userEvent.click(within(sheet).getByRole("button", { name: "Speak" }));
    await userEvent.click(await within(sheet).findByRole("button", { name: "Done" }));
    expect(await within(sheet).findByText("“Hello there”")).toBeInTheDocument();
    expect(mic.stopped()).toBe(1);
  });

  it("says when speech isn't set up", async () => {
    const off = { ready: false, seconds: null } as never;
    open("/voice?try=reading", { dictation: off, reading: off });
    expect(await screen.findByText(/isn’t set up/)).toBeInTheDocument();
    expect(await screen.findByLabelText("Play Heart")).toBeDisabled();
  });
});
