/** @file Tests for the Media page: numbers, making, the queue, and one picture's sheet. */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { MediaPage, Picture } from "../api/types";
import { fakeServer, renderPage, type SentRequest } from "../test/render";
import Media from "./Media";
import { daysLeft, pictureTitle, placeWords, queueWords, shapeOf } from "./media/words";

const API = "/api/v1/media";

function picture(id: string, prompt: string, over: Partial<Picture> = {}): Picture {
  return {
    id,
    status: "done",
    width: 1024,
    height: 768,
    created: "2026-01-02T10:00:00+00:00",
    started: null,
    finished: "2026-01-02T10:01:12+00:00",
    prompt,
    seed: 7,
    asked_by: "owner",
    seconds: 72,
    error: "",
    deleted: null,
    ...over,
  };
}

const HILLS = picture("img-1", "Hills at sunset, soft paper");
const RAIN = picture("img-2", "Rain on a window", { status: "queued" });
const TEA = picture("img-3", "Tea cup", { status: "running" });
const POSTER = picture("img-4", "Poster", { status: "failed", error: "It ran out of memory." });
const FERN = picture("img-5", "Fern", { deleted: new Date().toISOString() });

const page = (over: Partial<MediaPage> = {}): MediaPage => ({
  available: true,
  problem: "",
  queue: [TEA, RAIN],
  max_waiting: 20,
  waiting_for: "",
  seconds_left: 240,
  failed: [POSTER],
  pictures: [HILLS],
  total: 1,
  this_week: 1,
  deleted: [FERN],
  used_gb: 0.1,
  free_gb: 212.4,
  ...over,
});

/** Opens the page on `at` and returns the requests it made. */
async function open(at = "/media", media = page(), more = {}): Promise<SentRequest[]> {
  const sent = fakeServer({ [`GET ${API}`]: () => media, ...more });
  renderPage(<Media />, at);
  await screen.findByRole("heading", { level: 1 });
  return sent;
}

const posts = (sent: SentRequest[]) => sent.filter(({ method }) => method === "POST");

describe("Media", () => {
  it("counts the queue and the library, each opening what it counts", async () => {
    await open();
    const glance = screen.getByRole("navigation", { name: "At a glance" });
    const tile = (name: string) => within(glance).getByRole("link", { name });
    expect(tile("1 Making")).toHaveAttribute("href", "/media?show=queue");
    expect(tile("1 Waiting")).toHaveAttribute("href", "/media?show=queue");
    expect(tile("1 Failed")).toHaveAttribute("href", "/media?show=failed");
    expect(tile("~4 min Time left")).toBeInTheDocument();
    expect(tile("212 GB Free")).toHaveAttribute("href", "/system");
  });

  it("asks for a picture and empties the box", async () => {
    const sent = await open("/media", page(), { [`POST ${API}/pictures`]: () => page() });
    const box = screen.getByRole("textbox", { name: "Make a picture" });
    expect(screen.getByRole("button", { name: "Make it" })).toBeDisabled();
    await userEvent.type(box, "  A boat ");
    await userEvent.click(screen.getByRole("button", { name: "Make it" }));
    await waitFor(() => expect(box).toHaveValue(""));
    expect(posts(sent)[0]?.body).toEqual({ prompt: "A boat", shape: "wide" });
  });

  it("keeps the words when the server refuses them", async () => {
    const refuse = () => ({ status: 409, body: { error: "conflict", reason: "Full" } });
    const sent = await open("/media", page(), { [`POST ${API}/pictures`]: refuse });
    const box = screen.getByRole("textbox", { name: "Make a picture" });
    await userEvent.type(box, "A boat");
    await userEvent.click(screen.getByRole("button", { name: "Make it" }));
    await waitFor(() => expect(posts(sent)).toHaveLength(1));
    expect(box).toHaveValue("A boat");
  });

  it("can't ask when the queue is full or pictures aren't set up", async () => {
    await open("/media", page({ max_waiting: 2, available: false, problem: "Not set up." }));
    await userEvent.type(screen.getByRole("textbox", { name: "Make a picture" }), "A boat");
    expect(screen.getByRole("button", { name: "Make it" })).toBeDisabled();
    expect(screen.getByText(/queue is full/)).toBeInTheDocument();
    expect(screen.getByText("Not set up.")).toBeInTheDocument();
  });

  it("cancels a waiting picture but not the one being made", async () => {
    const sent = await open("/media", page(), {
      [`POST ${API}/pictures/img-2/cancel`]: () => page({ queue: [TEA] }),
    });
    expect(screen.queryByRole("button", { name: "Cancel Tea cup" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Cancel Rain on a window" }));
    await waitFor(() => expect(posts(sent)).toHaveLength(1));
  });

  it("opens a picture and deletes it, which closes the sheet", async () => {
    const sent = await open("/media", page(), {
      [`POST ${API}/pictures/img-1/delete`]: () => page(),
    });
    await userEvent.click(screen.getByRole("link", { name: HILLS.prompt }));
    const sheet = await screen.findByRole("dialog", { name: "Hills at sunset" });
    expect(within(sheet).getByText("1024 × 768")).toBeInTheDocument();
    expect(within(sheet).getByRole("link", { name: "Save" })).toHaveAttribute(
      "href",
      `${API}/pictures/img-1/file`,
    );
    await userEvent.click(within(sheet).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts(sent)).toHaveLength(1);
  });

  it("says why a picture failed and tries it again with its shape", async () => {
    const sent = await open("/media?show=failed&picture=img-4", page(), {
      [`POST ${API}/pictures`]: () => page(),
    });
    expect(screen.getByRole("heading", { level: 1, name: "Failed pictures" })).toBeInTheDocument();
    expect(await screen.findByText("It ran out of memory.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Save" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(posts(sent)[0]?.body).toEqual({ prompt: "Poster", shape: "wide" }));
  });

  it("puts a deleted picture back", async () => {
    const sent = await open("/media?show=deleted&picture=img-5", page(), {
      [`POST ${API}/pictures/img-5/restore`]: () => page(),
    });
    expect(await screen.findByText("Goes for good in 30 days.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Put back" }));
    await waitFor(() => expect(posts(sent)).toHaveLength(1));
  });

  it("has a page for the queue alone", async () => {
    await open("/media?show=queue");
    expect(screen.getByRole("heading", { level: 1, name: "Queue" })).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Make a picture" })).toBeNull();
  });
});

describe("words", () => {
  it("titles, places and shapes", () => {
    expect(pictureTitle(picture("a", ", x"))).toBe("Picture");
    expect(pictureTitle(picture("a", "y".repeat(60)))).toHaveLength(40);
    expect(placeWords(1)).toBe("Second in line");
    expect(placeWords(8)).toBe("9 in line");
    expect(shapeOf(picture("a", "x", { width: 768, height: 1024 }))).toBe("tall");
    expect(shapeOf(picture("a", "x", { width: 768, height: 768 }))).toBe("square");
  });

  it("says what the first waiting picture waits for", () => {
    const media = page({ queue: [RAIN, RAIN], waiting_for: "A coding job is running." });
    expect(queueWords(media, 0)).toBe("A coding job is running.");
    expect(queueWords(media, 1)).toBe("Second in line");
  });

  it("counts down 30 days and stops at none", () => {
    const now = new Date("2026-02-01T00:00:00Z");
    expect(daysLeft("2026-01-31T00:00:00Z", now)).toBe(29);
    expect(daysLeft("2025-01-01T00:00:00Z", now)).toBe(0);
  });
});
