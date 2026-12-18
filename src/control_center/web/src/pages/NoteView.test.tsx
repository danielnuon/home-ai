/**
 * @file NoteView: title, front matter words and body text render; no editor link when
 * editor_url is null; the link's href when set; a body with <script> text renders as text.
 */
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import type { NoteView } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import NoteView from "./NoteView";

const noteView = (overrides: Partial<NoteView> = {}): NoteView => ({
  rel: "todo.md",
  cls: "public",
  title: "Fix the leak",
  front: { next_action: "Call plumber", priority: "high" },
  body: "The kitchen sink is leaking. **Call the plumber** ASAP.",
  editor_url: null,
  ...overrides,
});

const page = () => (
  <Routes>
    <Route path="/notes/:cls/*" element={<NoteView />} />
  </Routes>
);

test("title renders", () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () => noteView(),
  });
  renderPage(page(), "/notes/public/todo.md");

  expect(screen.getByRole("heading", { name: "Fix the leak" })).toBeInTheDocument();
});

test("front matter words render", () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () => noteView(),
  });
  renderPage(page(), "/notes/public/todo.md");

  expect(screen.getByText("Call plumber")).toBeInTheDocument();
  expect(screen.getByText("high")).toBeInTheDocument();
});

test("body text renders", () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () => noteView(),
  });
  renderPage(page(), "/notes/public/todo.md");

  expect(screen.getByText("The kitchen sink is leaking.")).toBeInTheDocument();
});

test("no editor link when editor_url is null", () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () => noteView(),
  });
  renderPage(page(), "/notes/public/todo.md");

  expect(screen.queryByText("Open in editor")).not.toBeInTheDocument();
});

test("editor link href when set", () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () =>
      noteView({ editor_url: "/edit/public/todo.md" }),
  });
  renderPage(page(), "/notes/public/todo.md");

  const link = screen.getByRole("link", { name: "Open in editor" });
  expect(link).toHaveAttribute("href", "/edit/public/todo.md");
});

test("body with <script> text renders as text, no script element", () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () =>
      noteView({ body: "Run <script>alert('xss')</script> safely." }),
  });
  renderPage(page(), "/notes/public/todo.md");

  expect(screen.getByText(/Run <script>alert\('xss'\)<\/script> safely/)).toBeInTheDocument();
  const scripts = screen.queryAllByRole("presentation");
  // The Markdown renderer should not produce a <script> element
  const scriptElements = document.querySelectorAll("script");
  expect(scriptElements.length).toBe(0);
});
