/**
 * @file VaultSection: renders three groups from data, nothing on 404, nothing when empty.
 */
import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { VaultToday } from "../../api/types";
import { fakeServer, renderPage } from "../../test/render";
import { VaultSection } from "./VaultSection";

const vaultToday = (overrides: Partial<VaultToday> = {}): VaultToday => ({
  overdue: [],
  due_soon: [],
  waiting: [],
  ...overrides,
});

test("renders the three groups from data", () => {
  fakeServer({
    "GET /api/v1/vault-today": () =>
      vaultToday({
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
      }),
  });
  renderPage(<VaultSection />);

  expect(
    screen.getByRole("heading", { name: "Due and waiting" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Overdue" })).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: "Due soon" }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: "Waiting on others" }),
  ).toBeInTheDocument();
});

test("renders nothing on a 404 not_built answer", () => {
  fakeServer({
    "GET /api/v1/vault-today": () =>
      ({
        status: 404,
        body: { error: "not_built", reason: "vault service not built" },
      }),
  });
  const { container } = renderPage(<VaultSection />);

  expect(container).toBeEmptyDOMElement();
});

test("renders nothing when every list is empty", () => {
  fakeServer({ "GET /api/v1/vault-today": () => vaultToday() });
  const { container } = renderPage(<VaultSection />);

  expect(container).toBeEmptyDOMElement();
});
