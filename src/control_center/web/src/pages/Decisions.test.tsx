/**
 * @file Decisions (decision 258): stated reasons newest first, filtered by words and job, each
 * opening its job's timeline; read-only.
 */
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { QueueDecision, QueueDecisions } from "../api/types";
import { fakeServer, renderPage } from "../test/render";
import Decisions, { decisionRow, matching } from "./Decisions";

const decision = (overrides: Partial<QueueDecision> = {}): QueueDecision => ({
  id: "vs1-scan-class",
  attempt: 1,
  step: 3,
  time: "2026-12-18T10:00:00Z",
  reason: "Read the scanner stub first.",
  route: "local",
  model: "qwen",
  ...overrides,
});

const data = (): QueueDecisions => ({
  decisions: [
    decision(),
    decision({ id: "dj1-build-messages", step: 1, reason: "Escape the fence marker." }),
    decision({ id: "dj1-build-messages", step: 2, reason: "Run the checks.", route: "burst" }),
  ],
  jobs_read: 2,
});

test("matching filters by job, route and words, case ignored", () => {
  const all = data().decisions;
  expect(matching(all, null, null, "")).toHaveLength(3);
  expect(matching(all, "dj1-build-messages", null, "")).toHaveLength(2);
  expect(matching(all, null, "burst", "")).toEqual([all[2]]);
  expect(matching(all, null, null, "  FENCE ")).toEqual([all[1]]);
  expect(matching(all, "vs1-scan-class", null, "fence")).toEqual([]);
});

test("decisionRow links to the job's timeline and names step and route", () => {
  const now = Date.parse("2026-12-18T10:12:00Z");
  const row = decisionRow(decision(), now);
  expect(row.href).toBe("/agents?job=vs1-scan-class");
  expect(row.meta).toBe("vs1-scan-class · step 3 · 12 min ago");
  expect(row.status?.label).toBe("Local");
  expect(decisionRow(decision({ time: null }), now).meta).toBe("vs1-scan-class · step 3");
});

test("renders the reasons and narrows them by search", async () => {
  fakeServer({ "GET /api/v1/local-queue/decisions": () => data() });
  renderPage(<Decisions />);
  expect(await screen.findByRole("heading", { name: "Decisions", level: 1 })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Read the scanner stub/ })).toHaveAttribute(
    "href",
    "/agents?job=vs1-scan-class",
  );
  await userEvent.type(screen.getByRole("searchbox", { name: "Search the reasons" }), "checks");
  expect(screen.queryByRole("link", { name: /Read the scanner stub/ })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Run the checks/ })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /approve|stop|retry/i })).not.toBeInTheDocument();
});

test("says so when nothing matches", async () => {
  fakeServer({ "GET /api/v1/local-queue/decisions": () => ({ decisions: [], jobs_read: 0 }) });
  renderPage(<Decisions />);
  expect(await screen.findByText("No stated reasons match.")).toBeInTheDocument();
});
