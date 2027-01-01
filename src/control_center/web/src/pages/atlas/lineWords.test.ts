/** @file Tests for lineWords and placeWords formatting functions. */
import { expect, test } from "vitest";
import { lineWords, placeWords } from "./lineWords";

test("lineWords replaces a leading next_action prefix", () => {
  expect(lineWords("next_action: buy milk")).toBe("next step: buy milk");
  expect(lineWords("next_action:")).toBe("next_action:");
});

test("lineWords preserves inline non-leading next_action", () => {
  expect(lineWords("do next_action: buy milk")).toBe("do next_action: buy milk");
});

test("lineWords formats due dates with actual weekday", () => {
  expect(lineWords("due: 2026-12-26")).toBe("due: Saturday, December 26");
  expect(lineWords("due: 2024-02-29")).toBe("due: Thursday, February 29");
});

test("lineWords keeps invalid dates exactly as entered", () => {
  expect(lineWords("due: 2025-02-29")).toBe("due: 2025-02-29");
});

test("lineWords preserves trailing punctuation", () => {
  expect(lineWords("due: 2026-12-26!")).toBe("due: 2026-12-26!");
  expect(lineWords("due: 2025-02-29?")).toBe("due: 2025-02-29?");
});

test("lineWords preserves blank line as non-breaking space", () => {
  expect(lineWords("")).toBe("\u00A0");
});

test("lineWords preserves whitespace", () => {
  expect(lineWords("   ")).toBe("   ");
});

test("lineWords preserves HTML-like strings", () => {
  expect(lineWords("<b>bold</b>")).toBe("<b>bold</b>");
});

test("lineWords preserves link-like strings", () => {
  expect(lineWords("[link](http://example.com)")).toBe("[link](http://example.com)");
});

test("placeWords returns Quick notes for captures paths", () => {
  expect(placeWords("captures/note.md")).toBe("Quick notes");
  expect(placeWords("captures/folder/note.md")).toBe("Quick notes");
});

test("placeWords returns Notes for notes paths", () => {
  expect(placeWords("notes/idea.md")).toBe("Notes");
  expect(placeWords("notes/folder/deep.md")).toBe("Notes");
});

test("placeWords returns Projects for projects paths", () => {
  expect(placeWords("projects/plan.md")).toBe("Projects");
  expect(placeWords("projects/team/plan.md")).toBe("Projects");
});

test("placeWords returns plain first segment for other paths", () => {
  expect(placeWords("archive/old.md")).toBe("archive");
});
