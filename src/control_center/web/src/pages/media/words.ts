/**
 * @file Words and small rules for the Media page: a picture's title, when it was made, its place in
 * line, and its address.
 */
import type { MediaPage, Picture, PictureRequest } from "../../api/types";
import { writtenWords } from "../capture/words";

/** Pictures on the page before "All". */
export const SHOWN_FIRST = 8;
/** The longest description the server takes. */
export const WORDS_MAX = 1000;

const PLACES = ["First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth"];

/** The part of the description before the first comma or line, short enough for a heading. */
export function pictureTitle(picture: Picture): string {
  const [first = ""] = picture.prompt.split(/[,.\n]/);
  const title = first.trim() || "Picture";
  return title.length > 40 ? `${title.slice(0, 39).trimEnd()}…` : title;
}

/** "Second in line"; past the eighth, "9 in line". */
export const placeWords = (index: number): string => `${PLACES[index] ?? index + 1} in line`;

/** "Making it now", why the first one waits, or its place in line. */
export function queueWords(media: MediaPage, index: number): string {
  if (media.queue[index]?.status === "running") return "Making it now";
  return index === 0 && media.waiting_for ? media.waiting_for : placeWords(index);
}

/** "today, 2:20 PM, in 72 s". */
export function madeWords(picture: Picture, now = new Date()): string {
  const when = writtenWords(picture.finished ?? picture.created, now);
  return picture.seconds === null ? when : `${when}, in ${Math.round(picture.seconds)} s`;
}

/** Days until a deleted picture goes for good. */
export function daysLeft(deleted: string, now = new Date()): number {
  const gone = Date.parse(deleted) + 30 * 86_400_000;
  return Math.max(0, Math.ceil((gone - now.getTime()) / 86_400_000));
}

/** The shape to ask for to get the same picture size again. */
export function shapeOf({ width, height }: Picture): PictureRequest["shape"] {
  if (width === height) return "square";
  return width > height ? "wide" : "tall";
}

/** Where the picture itself is served. */
export const fileOf = (picture: Picture): string =>
  `/api/v1/media/pictures/${encodeURIComponent(picture.id)}/file`;

/** One picture's calls: cancel, delete or restore. */
export const changePath = (id: string, what: "cancel" | "delete" | "restore"): string =>
  `/media/pictures/${encodeURIComponent(id)}/${what}`;

/** The picture with this id, in whichever list holds it. */
export const findPicture = (media: MediaPage, id: string | null): Picture | undefined =>
  [...media.pictures, ...media.failed, ...media.deleted].find((picture) => picture.id === id);
