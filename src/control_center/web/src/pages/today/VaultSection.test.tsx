/**
 * @file VaultSection: the three groups from data, and nothing at all on a not_built answer or
 * when every list is empty.
 */
import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import type { VaultItem, VaultToday } from "../../api/types";
import { fakeServer, renderPage } from "../../test/render";
import { VaultSection } from "./VaultSection";

const item = (rel: string, title: string): VaultItem => ({
  rel,
  cls: "internal",
  title,
  due: "2026-12-20",
  detail: "",
  area: "home-yard",
});

const today = (overrides: Partial<VaultToday> = {}): VaultToday => ({
  overdue: [],
  due_soon: [],
  waiting: [],
  ...overrides,
});

test("renders the three groups from data", async () => {
  fakeServer({
    "GET /api/v1/vault-today": () =>
      today({
        overdue: [item("projects/roof.md", "Roof repair")],
        due_soon: [item("notes/crv.md#L3", "Renew registration")],
        waiting: [item("projects/gutters.md", "Gutters")],
      }),
  });
  renderPage(<VaultSection />);
  expect(await screen.findByRole("heading", { name: "Due and waiting" })).toBeInTheDocument();
  for (const name of ["Overdue", "Due soon", "Waiting on others"]) {
    expect(screen.getByRole("group", { name })).toBeInTheDocument();
  }
  expect(screen.getByRole("link", { name: /Renew registration/ })).toHaveAttribute(
    "href",
    "/notes/internal/notes/crv.md",
  );
});

test("renders nothing on a 404 not_built answer", async () => {
  const sent = fakeServer({
    "GET /api/v1/vault-today": () => ({ status: 404, body: { error: "not_built" } }),
  });
  renderPage(<VaultSection />);
  await waitFor(() => expect(sent.some((r) => r.path === "/api/v1/vault-today")).toBe(true));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("heading", { name: "Due and waiting" })).not.toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("renders nothing when every list is empty", async () => {
  const sent = fakeServer({ "GET /api/v1/vault-today": () => today() });
  renderPage(<VaultSection />);
  await waitFor(() => expect(sent.some((r) => r.path === "/api/v1/vault-today")).toBe(true));
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("heading", { name: "Due and waiting" })).not.toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});
