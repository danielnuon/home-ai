/**
 * @file Areas: renders each area's name and link, areaLine helper, problems line, and no controls.
 */
import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { AreaCard, AreasOverview } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import Areas, { areaLine } from "./Areas";

const area = (overrides: Partial<AreaCard> = {}): AreaCard => ({
  slug: "a1",
  name: "Personal",
  cls: "public",
  locked: false,
  open_projects: 2,
  overdue: 1,
  due_soon: 1,
  waiting: 1,
  obligations: 0,
  last_activity: null,
  ...overrides,
});

const overview = (overrides: Partial<AreasOverview> = {}): AreasOverview => ({
  areas: [area()],
  problems: 0,
  updated: null,
  destinations: [],
  ...overrides,
});

test("renders each area's name and link", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview() });
  renderPage(<Areas />);
  expect(await screen.findByRole("heading", { name: "Areas", level: 1 })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Personal/ })).toHaveAttribute("href", "/areas/a1");
});

test("areaLine for zero counts", () => {
  const card = area({ open_projects: 0, overdue: 0, due_soon: 0, waiting: 0 });
  expect(areaLine(card)).toBe("Nothing open");
});

test("areaLine for mixed counts", () => {
  const card = area({ open_projects: 2, overdue: 1, due_soon: 1, waiting: 1 });
  expect(areaLine(card)).toBe("2 open · 1 overdue · 1 due soon · 1 waiting");
});

test("areaLine omits zero counts", () => {
  const card = area({ open_projects: 3, overdue: 0, due_soon: 0, waiting: 0 });
  expect(areaLine(card)).toBe("3 open");
});

test("problems line shows only when problems > 0", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview({ problems: 3 }) });
  renderPage(<Areas />);
  expect(await screen.findByText(/3 notes have front matter Brain can't read/)).toBeInTheDocument();
});

test("no problems line when problems is 0", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview({ problems: 0 }) });
  renderPage(<Areas />);
  await screen.findByRole("link", { name: /Personal/ });
  expect(screen.queryByText(/notes have front matter/)).not.toBeInTheDocument();
});

test("no button on the page (read-only)", async () => {
  fakeServer({ "GET /api/v1/areas": () => overview() });
  renderPage(<Areas />);
  await screen.findByRole("link", { name: /Personal/ });
  const buttons = screen.queryAllByRole("button");
  expect(buttons).toHaveLength(0);
});

test("locked card shows 'Opens with your passkey' and no counts", async () => {
  fakeServer({
    "GET /api/v1/areas": () =>
      overview({ areas: [area({ locked: true, name: "Secret", slug: "secret" })] }),
  });
  renderPage(<Areas />);
  expect(await screen.findByRole("heading", { name: "Areas", level: 1 })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Secret/ })).toHaveAttribute("href", "/areas/secret");
  expect(screen.getByText(/Opens with your passkey/)).toBeInTheDocument();
  expect(screen.queryByText(/open/)).not.toBeInTheDocument();
});

test("unlocked card shows counts as before", async () => {
  fakeServer({
    "GET /api/v1/areas": () =>
      overview({ areas: [area({ locked: false, name: "Public", slug: "public" })] }),
  });
  renderPage(<Areas />);
  expect(await screen.findByRole("heading", { name: "Areas", level: 1 })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Public/ })).toHaveAttribute("href", "/areas/public");
  expect(screen.getByText(/2 open · 1 overdue · 1 due soon · 1 waiting/)).toBeInTheDocument();
});
