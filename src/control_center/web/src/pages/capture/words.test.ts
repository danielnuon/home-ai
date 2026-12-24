/**
 * @file Quick notes' words: when a note was written, counts, and which notes Atlas is offered.
 */
import { expect, test } from "vitest";
import type { RecentNote, VaultItem } from "../../api/types";
import { countWords, isQuickNote, noteChoices, writtenWords } from "./words";

const now = new Date(2026, 11, 23, 9, 0);
const at = (day: number, hour = 23) => new Date(2026, 11, day, hour, 30).toISOString();

test("a note's time is told by calendar day, not by 24 hours", () => {
  expect(writtenWords(at(23, 8), now)).toMatch(/^today, 8:30/);
  expect(writtenWords(at(22), now)).toBe("yesterday");
  expect(writtenWords(at(17), now)).toBe("Thursday");
  expect(writtenWords(at(16), now)).toBe("Dec 16");
});

test("a full list says it is only the newest", () => {
  expect(countWords(1, "note")).toBe("1 note");
  expect(countWords(29, "note")).toBe("29 notes");
  expect(countWords(30, "note")).toBe("30 newest");
});

test("only notes directly in captures are quick notes", () => {
  expect(isQuickNote("captures/a.md")).toBe(true);
  for (const rel of ["captures/x/a.md", "notes/a.md", "captures-old/a.md", "captures/"]) {
    expect(isQuickNote(rel)).toBe(false);
  }
});

const recent = (rel: string, cls: RecentNote["cls"] = "internal"): RecentNote => ({
  rel,
  cls,
  title: rel,
  area: "",
  written: at(22),
});
const item = (rel: string, cls: VaultItem["cls"] = "internal"): VaultItem => ({
  rel,
  cls,
  title: rel,
  due: null,
  detail: "",
  area: "home-yard",
});

test("each note is offered once, the open one first, and never a restricted one", () => {
  const open = { cls: "internal" as const, rel: "captures/b.md", title: "b", meta: "This note" };
  const today = {
    overdue: [item("projects/roof.md"), item("projects/roof.md#L4"), item("x.md", "restricted")],
    due_soon: [item("projects/roof.md")],
    waiting: [item("projects/app.md", "public")],
  };
  const listed = [recent("captures/a.md"), recent("captures/b.md"), recent("r.md", "restricted")];
  const choices = noteChoices(open, listed, today, undefined);
  expect(choices.map((c) => c.rel)).toEqual([
    "captures/b.md",
    "captures/a.md",
    "projects/roof.md",
    "projects/app.md",
  ]);
  expect(choices[0]?.meta).toBe("This note");
});
