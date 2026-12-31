/** @file Tests for the ChangeLines component showing before and after note lines. */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { NoteLines } from "../../api/types";
import { ChangeLines } from "./ChangeLines";

/** Builds a synthetic NoteLines object for tests. */
function makeNoteLines(
  overrides: Partial<NoteLines> & Pick<NoteLines, "rel" | "note" | "change">,
): NoteLines {
  return {
    rel: overrides.rel,
    note: overrides.note,
    change: overrides.change,
    came_from: overrides.came_from ?? "",
    removed: overrides.removed ?? [],
    added: overrides.added ?? [],
  };
}

describe("ChangeLines", () => {
  it("preserves repeated text and blank lines", () => {
    const note = makeNoteLines({
      rel: "notes/test",
      note: "Repeated lines",
      change: "changed",
      removed: ["hello", "hello", "", "world"],
      added: ["hello", "hello", "", "world", "again"],
    });
    render(<ChangeLines note={note} />);
    const paragraphs = screen.getAllByText("hello");
    expect(paragraphs).toHaveLength(4);
    const emptyP = screen.queryAllByText("\u00A0");
    expect(emptyP).toHaveLength(2);
  });

  it("shows Not set when changed has no removed and at least one added", () => {
    const note = makeNoteLines({
      rel: "notes/test",
      note: "New content",
      change: "changed",
      added: ["new line"],
    });
    render(<ChangeLines note={note} />);
    expect(screen.queryByText("Not set")).toBeInTheDocument();
  });

  it("shows in: Notes and in: Projects for a moved note", () => {
    const note = makeNoteLines({
      rel: "projects/alpha",
      note: "Moved around",
      change: "moved",
      came_from: "notes/beta",
      removed: ["old"],
      added: ["new"],
    });
    render(<ChangeLines note={note} />);
    const inNotes = screen.getByText("in: Notes");
    const inProjects = screen.getByText("in: Projects");
    expect(inProjects.parentElement?.querySelector(".at-after")).not.toBeNull();
  });

  it("uses custom labels Before and What Atlas changed", () => {
    const note = makeNoteLines({
      rel: "notes/test",
      note: "Custom labels",
      change: "changed",
      removed: ["before"],
      added: ["after"],
    });
    render(<ChangeLines note={note} labels={["Before", "What Atlas changed"]} />);
    expect(screen.getByText("Before")).toBeInTheDocument();
    expect(screen.getByText("What Atlas changed")).toBeInTheDocument();
  });

  it("keeps literal fake HTML and Markdown as visible text", () => {
    const note = makeNoteLines({
      rel: "notes/test",
      note: "Raw markup",
      change: "changed",
      removed: ["<script>evil</script>", "![img](http://x.com/fake.png)"],
      added: ["**bold**", "*italic*", "[link](http://x.com)"],
    });
    render(<ChangeLines note={note} />);
    expect(screen.getByText("<script>evil</script>")).toBeInTheDocument();
    expect(screen.getByText("![img](http://x.com/fake.png)")).toBeInTheDocument();
    expect(screen.getByText("**bold**")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows Not set for an added note with no removed lines", () => {
    const note = makeNoteLines({
      rel: "notes/test",
      note: "Brand new",
      change: "added",
      added: ["first line"],
    });
    render(<ChangeLines note={note} />);
    expect(screen.queryByText("Now")).not.toBeInTheDocument();
    expect(screen.getByText("After")).toBeInTheDocument();
    expect(screen.queryByText("Not set")).not.toBeInTheDocument();
  });

  it("shows Now and no After for a removed note", () => {
    const note = makeNoteLines({
      rel: "notes/test",
      note: "Gone",
      change: "removed",
      removed: ["gone forever"],
    });
    render(<ChangeLines note={note} />);
    expect(screen.getByText("Now")).toBeInTheDocument();
    expect(screen.queryByText("After")).not.toBeInTheDocument();
    expect(screen.queryByClassName("at-after")).not.toBeInTheDocument();
  });
});
