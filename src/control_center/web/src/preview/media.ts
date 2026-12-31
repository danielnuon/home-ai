/**
 * @file The preview's pictures and model test run, following the rules of the server's mock
 * backends (`backends/mock/media.py`, `finder.py`). No picture is ever made; kept in memory.
 */
import type { components } from "../api/schema";
import { conflict, notFound } from "./errors";

type S = components["schemas"];
type Picture = S["Picture"];
/** What the page asks for. */
export type Ask = S["PictureRequest"];

const MAX_WAITING = 20;
const SIZES = { square: [1024, 1024], wide: [1024, 768], tall: [768, 1024] } as const;

function sample(number: number, prompt: string, status: Picture["status"]): Picture {
  const at = new Date(Date.now() - number * 3_600_000).toISOString();
  const ended = status === "done" || status === "failed";
  return {
    id: `img-mock-${number}`,
    status,
    width: 1024,
    height: 768,
    created: at,
    started: ended ? at : null,
    finished: ended ? at : null,
    prompt,
    seed: 482_113 + number,
    asked_by: "owner",
    seconds: ended ? 72 : null,
    error: status === "failed" ? "The picture couldn't be made." : "",
    deleted: null,
  };
}

let made = 6;
let pictures: Picture[] = [
  sample(6, "Tea cup, simple line drawing", "queued"),
  sample(5, "Rain on a window, city lights", "queued"),
  sample(4, "Poster for the garden plan", "failed"),
  sample(3, "Hills at sunset, soft paper texture", "done"),
  sample(2, "A quiet lake in the morning", "done"),
  sample(1, "Fern in a clay pot", "done"),
];

/** The page's lists and numbers. */
export function mediaPage(): S["MediaPage"] {
  const kept = pictures.filter((picture) => picture.deleted === null);
  const queue = kept.filter(({ status }) => status === "queued").reverse();
  const done = kept.filter(({ status }) => status === "done");
  return {
    available: true,
    problem: "",
    queue,
    max_waiting: MAX_WAITING,
    waiting_for: queue.length ? "A coding job is running." : "",
    seconds_left: queue.length ? 72 * queue.length : null,
    failed: kept.filter(({ status }) => status === "failed"),
    pictures: done,
    total: done.length,
    this_week: done.length,
    deleted: pictures.filter((picture) => picture.deleted !== null),
    used_gb: 0.1,
    free_gb: 212,
  };
}

/** Changes one picture and answers with the page. */
function change(id: string, allowed: (p: Picture) => boolean, why: string, next: Partial<Picture>) {
  const found = pictures.find((picture) => picture.id === id);
  if (!found) throw notFound("That picture isn't here any more.");
  if (!allowed(found)) throw conflict(why);
  pictures = pictures.map((picture) => (picture === found ? { ...found, ...next } : picture));
  return mediaPage();
}

/** Adds a waiting picture. */
export function makePicture({ prompt, shape }: Ask) {
  if (mediaPage().queue.length >= MAX_WAITING)
    throw conflict(`${MAX_WAITING} pictures are already waiting.`);
  made += 1;
  const [width, height] = SIZES[shape];
  const next = { ...sample(0, prompt.trim(), "queued"), id: `img-mock-${made}`, width, height };
  pictures = [next, ...pictures];
  return mediaPage();
}

/** Takes a waiting picture out. */
export const cancelPicture = (id: string) =>
  change(id, (p) => p.status === "queued", "Only a waiting picture can be cancelled.", {
    status: "cancelled",
  });

/** Moves a finished or failed picture to Recently deleted. */
export const deletePicture = (id: string) =>
  change(
    id,
    (p) => (p.status === "done" || p.status === "failed") && p.deleted === null,
    "Only a finished picture can be deleted.",
    { deleted: new Date().toISOString() },
  );

/** Puts a deleted picture back. */
export const restorePicture = (id: string) =>
  change(id, (p) => p.deleted !== null, "That picture isn't deleted.", { deleted: null });

type Side = [name: string, score: number, speed: number];
const row = (family: string, now: Side, found: Side): S["FinderRow"] => ({
  family,
  current: now[0],
  current_score: now[1],
  current_tps: now[2],
  found: found[0],
  found_score: found[1],
  found_tps: found[2],
  better: found[0] !== now[0] && found[1] > now[1],
});

/** One finished test run of other models. */
export const modelFinder = (): S["ModelFinder"] => ({
  available: true,
  problem: "",
  started: "2026-12-20T10:10:00+00:00",
  finished: "2026-12-20T12:40:00+00:00",
  complete: true,
  tested: 4,
  rows: [
    row("CODE", ["Resident 35B", 0.64, 64], ["Sample Flash", 0.7, 58]),
    row("REVIEW", ["Reviewer 27B", 0.79, 41], ["Sample 26B", 0.83, 44]),
    row("CONVERSE", ["Resident 35B", 0.81, 64], ["Resident 35B", 0.81, 64]),
  ],
  refused: [
    { name: "Sample 90B", reasons: ["too large for this Mac"] },
    { name: "Sample 12B", reasons: ["a file differs from the maker's copy"] },
  ],
});
