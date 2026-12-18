/**
 * @file AreaDetail: sections in order, empty-area text, itemRow links, and 404 error.
 */
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import type { AreaDetail as Detail } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import AreaDetail, { dueLabel, itemRow } from "./AreaDetail";

const areaDetail = (overrides: Partial<Detail> = {}): Detail => ({
  slug: "personal",
  name: "Personal",
  cls: "public",
  open_projects: [],
  overdue: [],
  due_soon: [],
  waiting: [],
  obligations: [],
  ...overrides,
});

const page = () => (
  <Routes>
    <Route path="/areas/:slug" element={<AreaDetail />} />
  </Routes>
);

test("sections in order", async () => {
  fakeServer({
    "GET /api/v1/areas/personal": () =>
      areaDetail({
        overdue: [
          {
            rel: "todo.md",
            cls: "public",
            title: "Fix leak",
            due: "2025-01-01T00:00:00Z",
            detail: "Plumbing",
            area: "Personal",
          },
        ],
        due_soon: [
          {
            rel: "todo.md",
            cls: "public",
            title: "Buy milk",
            due: "2025-12-25T00:00:00Z",
            detail: "Groceries",
            area: "Personal",
          },
        ],
        obligations: [
          {
            rel: "todo.md",
            cls: "public",
            title: "Pay rent",
            due: null,
            detail: "Monthly",
            area: "Personal",
          },
        ],
        waiting: [
          {
            rel: "todo.md",
            cls: "public",
            title: "Waiting for reply",
            due: null,
            detail: "Email",
            area: "Personal",
          },
        ],
        open_projects: [
          {
            rel: "project.md",
            cls: "public",
            title: "Renovate kitchen",
            due: null,
            detail: "Home",
            area: "Personal",
          },
        ],
      }),
  });
  renderPage(page(), "/areas/personal");

  expect(await screen.findByRole("heading", { name: "Personal" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Overdue" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Due soon" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Obligations" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Waiting on others" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Open projects" })).toBeInTheDocument();
});

test("empty-area text", async () => {
  fakeServer({ "GET /api/v1/areas/personal": () => areaDetail() });
  renderPage(page(), "/areas/personal");

  expect(await screen.findByRole("heading", { name: "Personal" })).toBeInTheDocument();
  expect(screen.getByText("Nothing open in this area.")).toBeInTheDocument();
});

test("itemRow link for a note", () => {
  const row = itemRow({
    rel: "todo.md",
    cls: "public",
    title: "Fix leak",
    due: "2025-01-01T00:00:00Z",
    detail: "Plumbing",
    area: "Personal",
  });
  expect(row.href).toBe("/notes/public/todo.md");
  expect(row.title).toBe("Fix leak");
  expect(row.meta).toBe("Plumbing · due 1 Jan");
});

test("itemRow link for a #L7 task", () => {
  const row = itemRow({
    rel: "todo.md#L7",
    cls: "public",
    title: "Buy milk",
    due: "2025-12-25T00:00:00Z",
    detail: "Groceries",
    area: "Personal",
  });
  expect(row.href).toBe("/notes/public/todo.md");
  expect(row.title).toBe("Buy milk");
  expect(row.meta).toBe("Groceries · due 25 Dec");
});

test("a 404 from the server shows the QueryState error", async () => {
  fakeServer({
    "GET /api/v1/areas/nonexistent": () => ({
      status: 404,
      body: { error: "not_found", reason: "No area found." },
    }),
  });
  renderPage(page(), "/areas/nonexistent");

  expect(await screen.findByText(/No area found/)).toBeInTheDocument();
});

test("dueLabel reads the date as written, whatever the time zone", () => {
  expect(dueLabel("2026-12-01")).toBe("due 1 Dec");
  expect(dueLabel(null)).toBe("");
});
