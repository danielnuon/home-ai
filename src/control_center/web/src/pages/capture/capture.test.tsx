/**
 * @file Quick notes beyond the form: the lists, filing a note, asking Atlas, and nothing shown
 * for a part the installed Brain still holds.
 */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import type { AreaCard, NoteView as Note, RecentNote } from "../../api/types";
import { fakeServer, renderPage } from "../../test/render";
import Capture from "../Capture";
import NoteView from "../NoteView";

const API = "/api/v1";
const area = (slug: string, name: string, cls: AreaCard["cls"] = "internal"): AreaCard => ({
  slug,
  name,
  cls,
  open_projects: 0,
  overdue: 0,
  due_soon: 0,
  waiting: 0,
  obligations: 0,
  last_activity: null,
  locked: false,
});
const recent = (rel: string, title: string, cls: RecentNote["cls"] = "internal"): RecentNote => ({
  rel,
  title,
  cls,
  area: "home-yard",
  written: "2026-12-01T08:00:00Z",
});
const note = (rel: string, front: Note["front"], cls: Note["cls"] = "internal"): Note => ({
  rel,
  cls,
  title: "Furnace filter",
  front,
  body: "Buy two.",
  editor_url: null,
});

const captures = [
  recent("captures/filter.md", "Furnace filter"),
  recent("captures/soil.md", "Book about soil"),
  recent("captures/app.md", "App idea", "public"),
];

const answers = {
  [`GET ${API}/build`]: (): unknown => ({ live: false, areas: [] }),
  [`GET ${API}/areas`]: () => ({
    areas: [
      area("home-yard", "Home and yard"),
      area("reading", "Reading"),
      area("side", "Side projects", "public"),
    ],
    problems: 0,
    updated: null,
  }),
  [`GET ${API}/vault-recent/captures`]: (): unknown => ({ notes: captures }),
  [`GET ${API}/vault-recent/drafts`]: () => ({ notes: [recent("drafts/mail.md", "Email")] }),
  [`GET ${API}/vault-today`]: () => ({ overdue: [], due_soon: [], waiting: [] }),
  [`GET ${API}/notes/internal/captures/filter.md`]: () =>
    note("captures/filter.md", { type: "note", area: "home-yard" }),
  [`GET ${API}/notes/internal/notes/filter.md`]: () =>
    note("notes/filter.md", { type: "task", area: "reading", due: "2026-12-18" }),
  [`GET ${API}/notes/public/captures/app.md`]: () =>
    note("captures/app.md", { type: "note", area: "side" }, "public"),
  [`POST ${API}/capture/file`]: () => ({
    rel: "notes/filter.md",
    cls: "internal",
    change: "chg-1",
  }),
  [`POST ${API}/capture/jobs`]: () => ({ status: 202, body: { id: "job-1" } }),
};

const page = (
  <Routes>
    <Route path="/capture" element={<Capture />} />
    <Route path="/notes/:cls/*" element={<NoteView />} />
  </Routes>
);
const post = (sent: ReturnType<typeof fakeServer>, path: string) =>
  sent.find((r) => r.method === "POST" && r.path === `${API}${path}`);

test("captures and drafts are listed and open their notes", async () => {
  fakeServer(answers);
  renderPage(page, "/capture");
  const row = await screen.findByRole("link", { name: /Furnace filter/ });
  expect(row).toHaveAttribute("href", "/notes/internal/captures/filter.md");
  expect(row).toHaveTextContent("Home and yard");
  const drafts = await screen.findByRole("region", { name: "Drafts to review" });
  expect(await within(drafts).findByRole("link", { name: /Email/ })).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "To file" })).toHaveTextContent("3 notes");
});

test("parts the installed Brain holds are not shown and not asked for", async () => {
  const held = ["/vault-recent", "/capture/file", "/capture/jobs"].map((path) => ({
    path,
    name: path,
    status: "not_built",
    phase: "",
    note: "",
  }));
  const sent = fakeServer({
    ...answers,
    [`GET ${API}/build`]: () => ({ live: true, areas: held }),
  });
  renderPage(page, "/capture");
  await screen.findByRole("button", { name: "Save note" });
  await waitFor(() => expect(sent.some((r) => r.path === `${API}/build`)).toBe(true));
  for (const name of ["To file", "Newest notes", "Drafts to review", "Ask Atlas"]) {
    expect(screen.queryByRole("region", { name })).toBeNull();
  }
  expect(sent.filter((r) => r.path.includes("vault-recent"))).toEqual([]);
});

test("filing sends the choice, follows the note and offers the next one", async () => {
  const sent = fakeServer(answers);
  renderPage(page, "/notes/internal/captures/filter.md");
  const picker = await screen.findByLabelText("Area");
  expect(within(picker).queryByRole("option", { name: "Side projects" })).toBeNull();
  expect(picker).toHaveValue("home-yard");
  await userEvent.selectOptions(picker, "reading");
  await userEvent.type(screen.getByLabelText("Due (optional)"), "2026-12-18");
  await userEvent.click(screen.getByRole("button", { name: "File as a task" }));
  expect(await screen.findByText("This is now a task in Reading, due 18 Dec.")).toBeInTheDocument();
  expect(post(sent, "/capture/file")?.body).toEqual({
    cls: "internal",
    rel: "captures/filter.md",
    kind: "task",
    area: "reading",
    due: "2026-12-18",
  });
  const next = await screen.findByRole("link", { name: "Next note" });
  expect(next).toHaveAttribute("href", "/notes/internal/captures/soil.md");
});

test("a plain note is filed without the date typed for a task", async () => {
  const sent = fakeServer(answers);
  renderPage(page, "/notes/internal/captures/filter.md");
  await userEvent.type(await screen.findByLabelText("Due (optional)"), "2026-12-18");
  await userEvent.click(screen.getByRole("button", { name: "Note" }));
  expect(screen.queryByLabelText("Due (optional)")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "File as a note" }));
  await waitFor(() => expect(post(sent, "/capture/file")).toBeDefined());
  expect(post(sent, "/capture/file")?.body).toMatchObject({ kind: "note", due: null });
});

test("a refused filing keeps the form and says why", async () => {
  fakeServer({
    ...answers,
    [`POST ${API}/capture/file`]: () => ({
      status: 422,
      body: { error: "refused", reason: "A note with that name is already there." },
    }),
  });
  renderPage(page, "/notes/internal/captures/filter.md");
  await userEvent.click(await screen.findByRole("button", { name: "File as a task" }));
  expect(await screen.findByText("A note with that name is already there.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "File as a task" })).toBeEnabled();
});

test("a public quick note can't be filed, and a filed note has no form", async () => {
  fakeServer(answers);
  const shown = renderPage(page, "/notes/public/captures/app.md");
  expect(await screen.findByText("Brain can't file public notes yet.")).toBeInTheDocument();
  shown.unmount();
  renderPage(page, "/notes/internal/notes/filter.md");
  await screen.findByRole("region", { name: "Ask Atlas" });
  expect(screen.queryByRole("button", { name: /^File as/ })).toBeNull();
  expect(screen.queryByRole("region", { name: "Filed" })).toBeNull();
});

test("a summary needs a title, a question and a note", async () => {
  const sent = fakeServer(answers);
  renderPage(page, "/capture");
  await screen.findByRole("link", { name: /Furnace filter/ });
  await userEvent.click(screen.getByRole("button", { name: "Summarize notes" }));
  const start = screen.getByRole("button", { name: "Start the summary" });
  const sheet = within(screen.getByRole("dialog"));
  await userEvent.type(sheet.getByLabelText("Title"), "Roof");
  await userEvent.type(screen.getByLabelText("What do you want to know?"), "What is open?");
  expect(start).toBeDisabled();
  await userEvent.click(screen.getByRole("checkbox", { name: /Book about soil/ }));
  await userEvent.click(start);
  expect(await screen.findByText("Atlas has it")).toBeInTheDocument();
  expect(post(sent, "/capture/jobs")?.body).toEqual({
    kind: "summarize",
    title: "Roof",
    instructions: "What is open?",
    notes: [{ cls: "internal", rel: "captures/soil.md" }],
  });
});

test("suggestions start with every internal quick note picked", async () => {
  const sent = fakeServer(answers);
  renderPage(page, "/capture");
  await userEvent.click(await screen.findByRole("button", { name: "Suggest where notes go" }));
  expect(screen.queryByRole("checkbox", { name: /App idea/ })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Get suggestions" }));
  await screen.findByText("Atlas has it");
  expect(post(sent, "/capture/jobs")?.body).toMatchObject({
    kind: "triage",
    notes: [{ rel: "captures/filter.md" }, { rel: "captures/soil.md" }],
  });
});

test("a draft from a note has that note picked and may have none", async () => {
  fakeServer(answers);
  renderPage(page, "/notes/internal/captures/filter.md");
  await userEvent.click(
    await screen.findByRole("button", { name: "Write a draft from this note" }),
  );
  const own = screen.getByRole("checkbox", { name: /Furnace filter/ });
  expect(own).toBeChecked();
  await userEvent.click(own);
  const start = screen.getByRole("button", { name: "Start the draft" });
  expect(start).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Title"), "Mail");
  await userEvent.type(screen.getByLabelText("What should it say?"), "Thursday works.");
  expect(start).toBeEnabled();
});

test("no more than 20 notes can be picked", async () => {
  const many = Array.from({ length: 25 }, (_, i) => recent(`captures/n${i}.md`, `Number ${i}.`));
  fakeServer({ ...answers, [`GET ${API}/vault-recent/captures`]: () => ({ notes: many }) });
  renderPage(page, "/capture");
  await userEvent.click(await screen.findByRole("button", { name: "Suggest where notes go" }));
  expect(screen.getAllByRole("checkbox", { checked: true })).toHaveLength(20);
  expect(screen.getByRole("checkbox", { name: /Number 20\./ })).toBeDisabled();
  await userEvent.click(screen.getByRole("checkbox", { name: /Number 3\./ }));
  expect(screen.getByRole("checkbox", { name: /Number 20\./ })).toBeEnabled();
});
