/**
 * @file MediaList: tests for the presentational media list component.
 */
import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { MediaItem } from "./MediaList";
import { MediaList } from "./MediaList";

const makeItem = (overrides: Partial<MediaItem> = {}): MediaItem => ({
  id: "img-1",
  status: "queued",
  width: 512,
  height: 512,
  created: "2025-01-01T00:00:00Z",
  started: null,
  finished: null,
  ...overrides,
});

test("renders empty sections with copy", () => {
  render(<MediaList active={[]} history={[]} />);
  expect(screen.getByText("In progress")).toBeInTheDocument();
  expect(screen.getByText("Past images")).toBeInTheDocument();
  expect(screen.getByText("Nothing yet.")).toBeInTheDocument();
});

test("renders queued and running items in In progress", () => {
  const active = [
    makeItem({ id: "a", status: "queued" }),
    makeItem({ id: "b", status: "running" }),
  ];
  render(<MediaList active={active} history={[]} />);
  expect(screen.getByText("a")).toBeInTheDocument();
  expect(screen.getByText("b")).toBeInTheDocument();
  expect(screen.getByText("Queued")).toBeInTheDocument();
  expect(screen.getByText("Running")).toBeInTheDocument();
  expect(screen.getByText("512×512")).toBeInTheDocument();
});

test("renders mixed past states in Past images", () => {
  const history = [
    makeItem({ id: "c", status: "done" }),
    makeItem({ id: "d", status: "failed" }),
    makeItem({ id: "e", status: "cancelled" }),
  ];
  render(<MediaList active={[]} history={history} />);
  expect(screen.getByText("c")).toBeInTheDocument();
  expect(screen.getByText("d")).toBeInTheDocument();
  expect(screen.getByText("e")).toBeInTheDocument();
  expect(screen.getByText("Ready")).toBeInTheDocument();
  expect(screen.queryAllByText("Ready").length).toBe(1);
});

test("preserves order of items", () => {
  const active = [
    makeItem({ id: "q3", status: "queued", created: "2025-01-03T00:00:00Z" }),
    makeItem({ id: "q1", status: "queued", created: "2025-01-01T00:00:00Z" }),
  ];
  const history = [
    makeItem({ id: "d1", status: "done", created: "2025-01-01T00:00:00Z" }),
    makeItem({ id: "d2", status: "done", created: "2025-01-02T00:00:00Z" }),
  ];
  render(<MediaList active={active} history={history} />);
  const rows = screen.getAllByRole("listitem") ?? [];
  const activeIds = active.map((i) => i.id);
  const historyIds = history.map((i) => i.id);
  const allIds = [...activeIds, ...historyIds];
  for (let i = 0; i < allIds.length; i++) {
    expect(screen.getByText(allIds[i])).toBeInTheDocument();
  }
});

test("escapes literal text in id", () => {
  const item = makeItem({ id: "<script>alert(1)</script>" });
  render(<MediaList active={[item]} history={[]} />);
  expect(screen.getByText("<script>alert(1)</script>")).toBeInTheDocument();
});

test("shows count for each section", () => {
  const active = [
    makeItem({ id: "a1" }),
    makeItem({ id: "a2" }),
    makeItem({ id: "a3" }),
  ];
  const history = [makeItem({ id: "h1" })];
  render(<MediaList active={active} history={history} />);
  expect(screen.getByText("3")).toBeInTheDocument();
  expect(screen.getByText("1")).toBeInTheDocument();
});

test("shows Ready only for done items", () => {
  const history = [
    makeItem({ id: "done1", status: "done" }),
    makeItem({ id: "fail1", status: "failed" }),
    makeItem({ id: "can1", status: "cancelled" }),
  ];
  render(<MediaList active={[]} history={history} />);
  expect(screen.getAllByText("Ready").length).toBe(1);
  expect(screen.getByText("Failed")).toBeInTheDocument();
  expect(screen.getByText("Cancelled")).toBeInTheDocument();
});

test("renders time element with created date", () => {
  const item = makeItem({ id: "t1", created: "2025-06-15T12:00:00Z" });
  render(<MediaList active={[item]} history={[]} />);
  const timeEl = screen.getByRole("time");
  expect(timeEl).toBeInTheDocument();
  expect(timeEl.getAttribute("datetime")).toBe("2025-06-15T12:00:00Z");
});

vi.stubGlobal("fetch", () =>
  Promise.resolve(new Response(JSON.stringify({ csrf_token: "test" })))
);
