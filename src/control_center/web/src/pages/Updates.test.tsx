/**
 * @file Updates: tests desk-only update with copy and non-desk update with install.
 */
import { fireEvent, screen, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { AvailableUpdate, UpdatesOverview } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import Updates from "./Updates";

const deskUpdate = (overrides: Partial<AvailableUpdate> = {}): AvailableUpdate => ({
  commit: "a".repeat(40),
  short: "aaaaaaa",
  behind: 1,
  changes: [],
  files: 3,
  services: ["Brain"],
  needs_desk: true,
  desk_reasons: ["Desk files changed"],
  desk_command: "example command one && example command two",
  desk_account: "desk-user",
  desk_recovery: "recovery-key-123",
  version: "2026.1.0",
  versions: [
    {
      version: "2026.1.0",
      commit: "b".repeat(40),
      notes: "**Warning: breaking change**\n### Features\n- New feature",
    },
  ],
  factory_items: [],
  ...overrides,
});

const nonDeskUpdate = (overrides: Partial<AvailableUpdate> = {}): AvailableUpdate => ({
  commit: "b".repeat(40),
  short: "bbbbbbb",
  behind: 2,
  changes: [],
  files: 5,
  services: ["Brain", "Gate"],
  needs_desk: false,
  desk_reasons: [],
  desk_command: "",
  desk_account: "",
  desk_recovery: "",
  version: "2026.2.0",
  versions: [],
  factory_items: [],
  ...overrides,
});

const lastInstall = {
  state: "installed" as const,
  commit: "c".repeat(40),
  short: "ccccccc",
  message: "Previous update installed",
  updated_at: "2025-01-01T00:00:00Z",
  services: ["Brain"],
  progress: null,
};

const overview = (overrides: Partial<UpdatesOverview> = {}): UpdatesOverview => ({
  installed: "c".repeat(40),
  installed_short: "ccccccc",
  installed_version: "2025.12.0",
  checked_at: "2025-06-01T00:00:00Z",
  check_error: null,
  available: deskUpdate(),
  last_install: lastInstall,
  busy: false,
  ...overrides,
});

test("desk update shows command, copy button, no install, and clipboard works", async () => {
  const clipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, "clipboard");
  const clipboardSpy = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    value: { writeText: clipboardSpy },
    configurable: true,
  });

  try {
    fakeServer({ "GET /api/v1/updates": () => overview() });
    renderPage(<Updates />);

    const command = "example command one && example command two";
    expect(await screen.findByText(command)).toBeInTheDocument();

    expect(screen.getByRole("button", { name: "Copy commands" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Install" })).not.toBeInTheDocument();

    const commandEl = await screen.findByText(command);
    const versionNotes = await screen.findByText("2026.1.0");
    const lastInstallEl = await screen.findByText("Previous update installed");

    expect(commandEl.compareDocumentPosition(versionNotes)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(commandEl.compareDocumentPosition(lastInstallEl)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);

    const copyButton = screen.getByRole("button", { name: "Copy commands" });
    fireEvent.click(copyButton);
    await screen.findByText("Copied");

    expect(clipboardSpy).toHaveBeenCalledTimes(1);
    expect(clipboardSpy).toHaveBeenCalledWith(command);
  } finally {
    if (clipboardDescriptor) {
      Object.defineProperty(navigator, "clipboard", clipboardDescriptor);
    } else {
      Reflect.deleteProperty(navigator, "clipboard");
    }
  }
});

test("non-desk update shows Install, no command or copy button", async () => {
  fakeServer({
    "GET /api/v1/updates": () => ({
      ...overview(),
      available: nonDeskUpdate(),
    }),
  });
  renderPage(<Updates />);

  expect(await screen.findByRole("button", { name: "Install" })).toBeInTheDocument();
  expect(screen.queryByText("example command one && example command two")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Copy commands" })).not.toBeInTheDocument();
});

test("desk update with empty command shows unavailable message", async () => {
  fakeServer({
    "GET /api/v1/updates": () => overview({ available: deskUpdate({ desk_command: "" }) }),
  });
  renderPage(<Updates />);

  expect(
    await screen.findByText("Desk instructions are not available for this release."),
  ).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Copy commands" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Install" })).not.toBeInTheDocument();
  expect(screen.getByText("Desk files changed")).toBeInTheDocument();
});

test("clipboard unavailable shows fallback message", async () => {
  const descriptor = Object.getOwnPropertyDescriptor(navigator, "clipboard");
  Object.defineProperty(navigator, "clipboard", {
    value: undefined,
    configurable: true,
  });

  try {
    fakeServer({ "GET /api/v1/updates": () => overview() });
    renderPage(<Updates />);

    const command = "example command one && example command two";
    expect(await screen.findByText(command)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy commands" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Install" })).not.toBeInTheDocument();

    fireEvent.click(await screen.findByRole("button", { name: "Copy commands" }));
    expect(await screen.findByText(/Select the command/)).toBeInTheDocument();
    expect(await screen.findByText(command)).toBeInTheDocument();
  } finally {
    if (descriptor) {
      Object.defineProperty(navigator, "clipboard", descriptor);
    } else {
      Reflect.deleteProperty(navigator, "clipboard");
    }
  }
});

test("each factory item shows its own risk, commit and review", async () => {
  fakeServer({
    "GET /api/v1/updates": () =>
      overview({
        available: deskUpdate({
          factory_items: [
            { item: "alpha-module", risk: "R0", audited: false, commit: "1".repeat(40) },
            { item: "beta-module", risk: "R1", audited: true, commit: "2".repeat(40) },
          ],
        }),
      }),
  });
  renderPage(<Updates />);

  expect(await screen.findByText("Local factory changes")).toBeInTheDocument();
  const row = (name: string) => screen.getByText(name).closest("li") ?? document.body;
  const alpha = row("alpha-module");
  const beta = row("beta-module");
  expect(within(alpha).getByText("R0 1111111")).toBeInTheDocument();
  expect(within(alpha).getByText(/Reviewed by the local reviewer only\./)).toBeInTheDocument();
  expect(within(alpha).queryByText(/audited by Claude/)).not.toBeInTheDocument();
  expect(within(beta).getByText("R1 2222222")).toBeInTheDocument();
  expect(within(beta).getByText(/Also audited by Claude\./)).toBeInTheDocument();
  expect(within(beta).queryByText(/local reviewer only/)).not.toBeInTheDocument();
});

test("no factory items means no factory heading", async () => {
  fakeServer({ "GET /api/v1/updates": () => overview({ available: deskUpdate() }) });
  renderPage(<Updates />);

  expect(await screen.findByRole("button", { name: "Copy commands" })).toBeInTheDocument();
  expect(screen.queryByText("Local factory changes")).not.toBeInTheDocument();
});

test("a release Brain can install shows its factory items too", async () => {
  fakeServer({
    "GET /api/v1/updates": () =>
      overview({
        available: nonDeskUpdate({
          factory_items: [
            { item: "gamma-module", risk: "R2", audited: false, commit: "3".repeat(40) },
          ],
        }),
      }),
  });
  renderPage(<Updates />);

  expect(await screen.findByText("R2 3333333")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Install" })).toBeInTheDocument();
});
