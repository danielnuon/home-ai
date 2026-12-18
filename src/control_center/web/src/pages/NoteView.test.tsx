/**
 * @file NoteView: title, front matter words and body text render; no editor link when
 * editor_url is null; the link's href when set; a body with <script> text renders as text.
 */
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import type { NoteView as Note } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import NoteView, { editorHref, frontLabel } from "./NoteView";

const noteView = (overrides: Partial<Note> = {}): Note => ({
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

test("title renders", async () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () => noteView(),
  });
  renderPage(page(), "/notes/public/todo.md");

  expect(await screen.findByRole("heading", { name: "Fix the leak" })).toBeInTheDocument();
});

test("front matter words render", async () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () => noteView(),
  });
  renderPage(page(), "/notes/public/todo.md");

  expect(await screen.findByText("Call plumber")).toBeInTheDocument();
  expect(screen.getByText("Next action")).toBeInTheDocument();
  expect(screen.getByText("high")).toBeInTheDocument();
});

test("body text renders", async () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () => noteView(),
  });
  renderPage(page(), "/notes/public/todo.md");

  expect(await screen.findByText(/The kitchen sink is leaking/)).toBeInTheDocument();
});

test("no editor link when editor_url is null", async () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () => noteView(),
  });
  renderPage(page(), "/notes/public/todo.md");

  await screen.findByRole("heading", { name: "Fix the leak" });
  expect(screen.queryByText("Open in editor")).not.toBeInTheDocument();
});

test("editor link href when set", async () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () =>
      noteView({ editor_url: "obsidian://open?path=todo.md" }),
  });
  renderPage(page(), "/notes/public/todo.md");

  const link = await screen.findByRole("link", { name: "Open in editor" });
  expect(link).toHaveAttribute("href", "obsidian://open?path=todo.md");
});

test("body with <script> text renders as text, no script element", async () => {
  fakeServer({
    "GET /api/v1/notes/public/todo.md": () =>
      noteView({ body: "Run <script>alert('xss')</script> safely." }),
  });
  renderPage(page(), "/notes/public/todo.md");

  expect(
    await screen.findByText(/Run <script>alert\('xss'\)<\/script> safely/),
  ).toBeInTheDocument();
  const scriptElements = document.querySelectorAll("script");
  expect(scriptElements.length).toBe(0);
});

test("front matter keys read as words", () => {
  expect(frontLabel("next_action")).toBe("Next action");
});

test("only known editor schemes become a link", () => {
  expect(editorHref("javascript:alert(1)")).toBeNull();
  expect(editorHref("https://example.com")).toBeNull();
  expect(editorHref("vscode://file/x.md")).toBe("vscode://file/x.md");
  expect(editorHref(null)).toBeNull();
});
