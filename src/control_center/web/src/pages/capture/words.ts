/**
 * @file Words and small rules for Quick notes: when a note was written, which notes can be filed,
 * and which notes Atlas can be given.
 */
import type { AreaCard, JobNote, RecentNote, VaultToday } from "../../api/types";

/** The most notes one job may read (the server refuses more). */
export const JOB_NOTES_MAX = 20;
/** The most notes one list holds; a full list says it is only the newest. */
const LIST_MAX = 30;

const DAY_MS = 86_400_000;

/** "today, 8:10 AM", "yesterday", "Monday" within the last week, else "Dec 3". */
export function writtenWords(at: string, now = new Date()): string {
  const then = new Date(at);
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((midnight(now) - midnight(then)) / DAY_MS);
  if (days <= 0) {
    return `today, ${then.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}`;
  }
  if (days === 1) return "yesterday";
  if (days < 7) return then.toLocaleDateString([], { weekday: "long" });
  return then.toLocaleDateString([], { month: "short", day: "numeric" });
}

/** An area's name, or its slug when Brain doesn't list it. */
export const areaName = (slug: string, areas: readonly AreaCard[] = []): string =>
  areas.find((a) => a.slug === slug)?.name ?? slug;

/** "Home and yard · yesterday", with "Public" for a public note. */
export function noteMeta(note: RecentNote, areas: readonly AreaCard[] | undefined): string {
  const parts = [note.area && areaName(note.area, areas), note.cls === "public" && "Public"];
  return [...parts, writtenWords(note.written)].filter(Boolean).join(" · ");
}

/** "1 note", "3 notes", or "30 newest" when the list is full. */
export function countWords(count: number, one: string): string {
  if (count >= LIST_MAX) return `${count} newest`;
  return `${count} ${one}${count === 1 ? "" : "s"}`;
}

/** The address of a note's page. */
export const noteLink = (note: { cls: string; rel: string }): string =>
  `/notes/${note.cls}/${note.rel}`;

/** Whether the note is still in the folder new quick notes go to. */
export const isQuickNote = (rel: string): boolean => /^captures\/[^/]+$/.test(rel);

/** One note Atlas can be given. */
export interface NoteChoice extends JobNote {
  title: string;
  meta: string;
}

/** A note's identity across lists. */
export const choiceKey = (note: JobNote): string => `${note.cls}:${note.rel}`;

/**
 * The notes to pick from, each once: the open note first, then the newest quick notes and drafts,
 * then what Today lists as due or waiting. Restricted notes are never offered.
 */
export function noteChoices(
  open: NoteChoice | undefined,
  recent: readonly RecentNote[],
  today: VaultToday | undefined,
  areas: readonly AreaCard[] | undefined,
): NoteChoice[] {
  const found = new Map<string, NoteChoice>();
  const add = (note: NoteChoice) => {
    if (!found.has(choiceKey(note))) found.set(choiceKey(note), note);
  };
  if (open) add(open);
  for (const { cls, rel, ...note } of recent) {
    if (cls !== "restricted")
      add({ cls, rel, title: note.title, meta: noteMeta({ cls, rel, ...note }, areas) });
  }
  const listed = today ? [...today.overdue, ...today.due_soon, ...today.waiting] : [];
  for (const item of listed) {
    // A checklist line ("#L12") stands for its note; the line's words are not the note's title.
    const [rel = "", line] = item.rel.split("#L");
    if (item.cls === "restricted" || line !== undefined) continue;
    add({ cls: item.cls, rel, title: item.title, meta: areaName(item.area, areas) });
  }
  return [...found.values()];
}
